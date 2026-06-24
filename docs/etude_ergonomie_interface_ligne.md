# Étude de cas - interface opérateur MSP/SPC pour ligne de conditionnement

## Objectif utilisateur

L'opérateur atelier ne cherche pas d'abord à analyser toute la statistique. Il veut répondre vite à quatre questions :

1. La ligne est-elle sous contrôle ?
2. Combien de flacons sont actuellement sur la ligne ?
3. Quel poste demande une action ?
4. Quelle action faire maintenant ?

Le qualiticien, lui, doit pouvoir ouvrir la carte, vérifier les limites, modifier la configuration, importer des données et déclencher des dérives de simulation.

## Enseignements du cours QSP

Le cours présente la carte moyenne-étendue comme la carte de contrôle centrale :

- la carte des moyennes Xbar détecte un décentrage du procédé ;
- la carte des étendues R détecte une dégradation de la dispersion ;
- une dispersion qui augmente peut faire chuter la capabilité et demande une réaction plus forte ;
- la lecture opérationnelle associe chaque signal à une action : réglage, recherche d'origine, arrêt/sécurisation, nouveau prélèvement.

Dans l'application, la page carte affiche donc :

- `Carte des moyennes Xbar` ;
- `Carte des étendues R` ;
- cible, LIC/LSC, LI/LS ;
- zone centrale du tiers de la carte ;
- rappel des formules du cours ;
- bloc `Lecture QSP` avec interprétation moyenne / étendue / action.

## Références HMI utilisées

ISA-101 décrit une démarche HMI centrée sur sécurité, utilisabilité, efficacité et amélioration continue. Pour cette application, cela se traduit par une séparation claire entre écran opérateur et écran qualiticien. Source : [ISA-101 Series of Standards](https://www.isa.org/standards-and-publications/isa-standards/isa-101-standards).

Les pratiques High Performance HMI recommandent une base visuelle sobre, souvent en gris, et l'usage de couleurs surtout pour les états anormaux. L'application évite donc une ligne trop décorative : le vert/orange/rouge sert à diriger l'attention. Source : [Inductive Automation - High Performance HMI Techniques](https://www.docs.inductiveautomation.com/docs/7.9/visualization-and-dashboards/understanding-components/high-performance-hmi-techniques).

NN/g distingue les dashboards opérationnels des dashboards analytiques : un écran opérationnel doit être compris rapidement pendant une tâche temps réel. L'accueil opérateur privilégie donc de grands compteurs, un schéma de ligne, et des actions immédiates. Source : [Nielsen Norman Group - Dashboards](https://www.nngroup.com/articles/dashboards-preattentive/).

Les écrans de statut cellule en automatisme affichent les capteurs, convoyeurs et zones actives pour aider l'opérateur à trouver rapidement le point bloquant. L'application ajoute donc une position simulée des flacons et un compteur par poste. Source : [Motion Controls Robotics - HMI Cell Status Screen](https://motioncontrolsrobotics.com/resources/tech-talk-articles/a-guide-to-knowing-your-hmi-cell-status-screen/).

Les guides HMI industriels insistent aussi sur la navigation rapide et le groupement logique des alarmes. L'application garde une navigation courte : ligne -> poste -> paramètre -> carte, avec les règles déclenchées directement visibles. Source : [Rockwell Automation Process HMI Style Guide](https://literature.rockwellautomation.com/idc/groups/literature/documents/wp/proces-wp023_-en-p.pdf).

## Choix d'interface retenus

- Accueil atelier : affiche d'abord la simulation active, les flacons en ligne, les flacons terminés, les défauts détectés et la cadence.
- Convoyeur : montre les flacons virtuels et leur position relative aux postes.
- Format actif : un seul format peut être présent sur le convoyeur. Le changement de format est traité comme un changement de série avec arrêt, purge de la session simulée et redémarrage explicite.
- Bouchonnage : l'interface opérateur garde les paramètres exploitables pour le projet MSP, soit couple de serrage et course verticale. Les indicateurs présence/sens bouchon ont été retirés de la configuration initiale pour éviter de disperser l'attention.
- Remplissage : la pression d'alimentation est complétée par une viscosité estimée. Dans la simulation, le volume suit la relation simplifiée `V ≈ nominal × (pression / pression_ref) / (viscosite / viscosite_ref)`, ce qui rend exploitable le lien pression-viscosité-volume.
- Postes : chaque poste indique son état et le nombre de flacons dans sa zone.
- Paramètres : les paramètres sont encore cliquables, mais ne dominent plus l'écran opérateur.
- Carte QSP : la statistique détaillée reste disponible, mais accompagnée d'une interprétation concrète.
- Qualité : les outils de configuration, CSV et simulation restent accessibles dans le rôle qualiticien.

## Scénario de démonstration conseillé

1. Ouvrir l'application en rôle `Opérateur`.
2. Montrer que la ligne est en `Simulation ligne`, avec flacons en cours.
3. Ouvrir `Remplissage > Volume net`.
4. Passer en rôle `Qualité`.
5. Injecter une dérive `Viscosité / pression` vers le bas.
6. Revenir en rôle `Opérateur`.
7. Montrer que l'alerte indique la règle, l'interprétation QSP et l'action à mener.
8. Modifier une limite ou une règle dans `Config` pour prouver que le plan de surveillance reste déclaratif.
