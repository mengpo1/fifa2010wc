# Harnais complet, archivé

Ces deux fichiers sont l'ancien harnais de cycle de vie, celui qui suivait les PID, signalait les
processus et les groupes, parcourait les descendants et supprimait les sockets. Décision **D-039**
les retire des exécutions réelles au profit d'un harnais réduit, `../drive_guard.sh`, qui confie le
cycle de vie à systemd.

Ils sont **conservés et non supprimés** pour deux raisons.

La première est documentaire : trois revues indépendantes y ont trouvé, chacune, au moins un chemin
par lequel il déclarait propre ce qui ne l'était pas. Les réserves H8 à H14, HID-01 à HID-04, R1 à
R3, puis F1 à F14 et D1 à D3 sont consignées au registre des incidents en face de ce code ; effacer
le code rendrait ces fiches illisibles.

La seconde est une leçon qu'il vaut mieux garder sous les yeux : la difficulté n'était pas une suite
de maladresses, mais la **nature** de la tâche. Prouver en shell qu'un PID, un groupe de processus,
une unité et un inode sont encore ceux qu'on a enregistrés demande des garanties qu'un script ne peut
pas tenir — et chaque correction apportée à l'un ouvrait une fenêtre sur un autre. Le dernier défaut
trouvé, D1, avait été **créé** par la correction du précédent.

Rien ici n'est exécuté : ces fichiers ne sont référencés par aucun contrôle et par aucun script.
Les cas de régression qui portaient sur des mécanismes conservés ont été repris dans la nouvelle
suite ; ceux qui ne portaient que sur les mécanismes retirés — signaux aux PID et aux groupes,
parcours des descendants, suppression de sockets, repli vers un confinement plus faible — restent
ici, où ils documentent ce qui a été retiré et pourquoi.
