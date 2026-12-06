"""fifa2010wc: a synthetic private folder for the game host (app/wc2010_host.cmake).

Writes, under <out>:
- generated/default and generated/fifadllzf: what `rexglue codegen` writes for a manifest with an
  entrypoint and one DLL module, rendered from the codegen templates of the pinned ReXGlue
  source (resources/templates/codegen), with one small function in each module;
- host/CMakeLists.txt: the template of the repository (config/private-template/host).

The functions are written here (a register move and a return), at made-up addresses. Nothing is
read from an XEX or from a file of the game. The inja templates are rendered by jinja2, which
reads the same syntax for every construct these templates use.

Usage: make_generated.py <rexglue source> <repository> <out>
"""

import os
import shutil
import sys

import jinja2


class CBool:
    """A flag that prints as C++ (`true`, `false`) and tests as a boolean, as in inja."""

    def __init__(self, value):
        self.value = value

    def __bool__(self):
        return self.value

    def __str__(self):
        return "true" if self.value else "false"


FLAGS = {name: CBool(False) for name in (
    "skip_lr", "ctr_as_local", "xer_as_local", "reserved_as_local", "skip_msr", "cr_as_local",
    "non_argument_as_local", "non_volatile_as_local")}


def data(project, base, is_dll, has_dll, function, value):
    return {
        "project": project,
        "image_base": f"0x{base:X}",
        "image_size": "0x10000",
        "code_base": f"0x{base + 0x100:X}",
        "code_size": "0x100",
        "shim_heap": 0,
        "thunk_reserve_size": "0x10000",
        "has_dll_modules": has_dll,
        "is_dll": is_dll,
        "config_flags": FLAGS,
        "functions": [{"name": function, "address": f"0x{base + 0x100:X}",
                       "below_code_base": False, "is_import": False,
                       "is_module_import": False}],
        "call_usage": [],
        "recomp_files": [f"{project}_recomp.0.cpp"],
        "_value": value,
    }


def write(path, text):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def module(env, folder, d):
    project = d["project"]
    for name, template in (("sources.cmake", "sources_cmake"), (f"{project}_pch.h", "pch_h"),
                           (f"{project}_funcs.h", "funcs_h"), (f"{project}_init.h", "init_h"),
                           (f"{project}_init.cpp", "init_cpp"),
                           (f"{project}_register.cpp", "register_cpp")):
        write(os.path.join(folder, name), env.get_template(f"codegen/{template}.inja").render(d))
    function = d["functions"][0]["name"]
    # The layout of codegen_writer.cpp: a per-file declaration header, then the bodies, as
    # function_graph.cpp emits them.
    write(os.path.join(folder, f"{project}_funcs.0.h"),
          f'#pragma once\n\n#include "{project}_pch.h"\n\nDECLARE_REX_FUNC({function});\n')
    write(os.path.join(folder, f"{project}_recomp.0.cpp"),
          f'#include "{project}_funcs.0.h"\n\n'
          f"DEFINE_REX_FUNC({function}) {{\n\tREX_FUNC_PROLOGUE();\n"
          f"\tctx.r3.u64 = {d['_value']};\n\treturn;\n}}\n\n")


def main(argv):
    source, repo, out = argv[1:4]
    env = jinja2.Environment(
        loader=jinja2.FileSystemLoader(os.path.join(source, "resources", "templates")),
        keep_trailing_newline=True, undefined=jinja2.StrictUndefined)
    env.globals["cmake_var"] = lambda name: "${" + name + "}"

    entry = data("wc2010", 0x82000000, False, True, "sub_82000100", 7)
    dll = data("fifadllzf", 0x82100000, True, False, "sub_82100100", 9)
    module(env, os.path.join(out, "generated", "default"), entry)
    module(env, os.path.join(out, "generated", "fifadllzf"), dll)
    # module_registry.cpp and dll_targets.cmake go with the entrypoint
    # (project_recompiler.cpp:632-700), with the paths of the manifest template.
    registry = {"project": "wc2010", "dll_modules": [{
        "pe_name": "fifadllzf.xex",
        "guest_path": "/Device/Harddisk0/Partition1/fifadllzf.xex",
        "shared_lib_name": "wc2010_fifadllzf"}]}
    write(os.path.join(out, "generated", "default", "module_registry.cpp"),
          env.get_template("codegen/module_registry_cpp.inja").render(registry))
    targets = {"project": "wc2010", "dll_modules": [{
        "project": "fifadllzf", "target_name": "fifadllzf", "lib_name": "wc2010_fifadllzf",
        "output_dir": "../generated/fifadllzf"}]}
    write(os.path.join(out, "generated", "default", "dll_targets.cmake"),
          env.get_template("codegen/dll_targets_cmake.inja").render(targets))
    os.makedirs(os.path.join(out, "host"), exist_ok=True)
    shutil.copyfile(os.path.join(repo, "config", "private-template", "host", "CMakeLists.txt"),
                    os.path.join(out, "host", "CMakeLists.txt"))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
