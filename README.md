# LeGerme

**Playtest 01 — Contrat scientifique / Lost Humanity, 2155.**

Un jeu autonome de construction sous contrat. Concevoir une station, déléguer le chantier à des robots, recevoir des rapports anciens, puis incarner Mira Sen et rendre le laboratoire habitable et exploitable. Ce n'est pas l'atelier scientifique de Lost Humanity.

## Jouer

Python 3.11+ ; aucun paquet à installer. À la racine du dossier :

```sh
python -S -m germe --seed germe-2155 --save partie.sqlite
```

Le navigateur s'ouvre sur `http://127.0.0.1:8766`. Si le port est occupé, ajouter `--port 0` et ouvrir l'adresse affichée. Fermer le serveur avec Ctrl+C ; relancer la même commande avec le même fichier pour reprendre. Pour rejouer, choisir un autre fichier SQLite. La graine initialise une nouvelle sauvegarde uniquement. Le serveur n'écoute que sur la boucle locale.

Le contrat demande deux laboratoires fonctionnels, un accès contrôlé, quatre couchettes, des installations alimentées, des recherches et des inspections locales. Le plan proposé est modifiable : choisir un module parent, une case libre adjacente (ou un étage soutenu), un type, un montage et un accès. Tourner la vue, choisir l'étage, ouvrir ou fermer les faces, autoriser ou verrouiller les extensions. Le sas contrôlé laisse passer le personnel, pas la poussière, par convention de jeu. Les modules libres mal montés en faible pesanteur ne fonctionnent pas.

Les robots utilisent les kits et les crédits ; ils construisent en autonomie. Les rapports et ordres sont décalés. Après arrivée de l'équipe, les déplacements, réparations, inspections, repos et délais ont des conséquences. Un audit complet et une livraison sous réserves sont deux issues distinctes. L'interface ne propose pas de bouton de retour en arrière ; une mission terminée peut exporter sa chronique.

**Parcours de découverte :** examiner les trois doctrines et le devis, puis expédier le germe. Essayer de livrer sans lire la solution de référence. Une fois la partie terminée, noter ce qui était clair, les décisions dont on se souvient et ce qui n'a été que de la microgestion.

## Tests et preuves

```sh
python -S -m unittest discover -s tests -v
python -S -m germe.playtest --output une-nouvelle-campagne
```

Les résultats locaux et les empreintes sont dans `receipts/playtest-01/`. Les tests du logiciel ne sont pas un essai humain. Les seuils, prix et unités de jeu ne sont pas des données empiriques. Le moteur de vol, la dynamique gravitationnelle complète, le simulateur social Worldfit et la campagne inter-jeux ne sont pas importés. Les cellules de 6 m sont une abstraction de module ; le moteur de passage est une extraction des primitives 3D du Vaisseau. Voir `germe/vendor/PROVENANCE.json` pour les sources et leurs limites.
