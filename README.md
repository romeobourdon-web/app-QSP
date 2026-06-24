# Application MSP/SPC - ligne de conditionnement savon liquide

Application web configurable pour surveiller une ligne fictive de conditionnement de savon liquide. Le backend calcule les cartes MSP/SPC, le frontend affiche les états opérateur/qualité, et SQLite conserve la configuration, les mesures, les règles et l'historique.

## Stack

- Backend : FastAPI, SQLAlchemy, SQLite
- Frontend : React, Vite, Recharts
- Temps réel : WebSocket `/ws/live`
- Configuration initiale : `backend/seed/spc_seed.json`

## Lancement

### Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m app.seed_data --reset --demo-points 40
uvicorn app.main:app --reload
```

API : `http://127.0.0.1:8000`

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Interface : `http://127.0.0.1:5173`

## Partager à distance

Pour donner une vraie URL à d'autres personnes, déployer le backend sur Render puis le frontend sur Vercel. Le guide prêt à suivre est ici : `docs/deploiement_partage_amis.md`.

## Structure

- `backend/app/models.py` : tables SQLAlchemy pour formats, postes, paramètres, specs, règles, coefficients, mesures, alarmes et audit.
- `backend/app/spc.py` : moteur SPC pur, indépendant de FastAPI et de la source des données.
- `backend/app/simulation.py` : génération de mesures et injection de dérives.
- `backend/app/main.py` : API REST, WebSocket, import CSV, normes et journal des alarmes.
- `backend/seed/spc_seed.json` : plan de surveillance L1 et coefficients MSP.
- `frontend/src/App.jsx` : interface opérateur/qualiticien.
- `frontend/src/styles.css` : mise en forme de l'application.
- `docs/etude_ergonomie_interface_ligne.md` : justification ergonomique de l'écran opérateur et de la lecture QSP.

## Principe de configuration

Le code ne contient pas de seuil métier lié aux formats ou aux postes. Le moteur connaît seulement des concepts génériques : `Format`, `Workstation`, `Parameter`, `FormatSpec`, `DetectionRule`, `Measurement`, `SpcCoefficient`.

Les valeurs métier du sujet, par exemple 95,5 mL pour le format 100 mL ou 1,35 N.m pour le couple de bouchonnage, sont chargées comme données via `backend/seed/spc_seed.json`, puis modifiables dans l'interface.

## Modifier sans toucher au code

Dans l'interface, passer le rôle sur `Qualité`, puis ouvrir `Config`.

Actions possibles :

- changer le format actif via le panneau `Changement de série` en rôle `Qualité` ;
- ouvrir l'arborescence Ligne > Poste > Paramètre ;
- modifier directement Cible, TI, TS, taille de sous-groupe et fréquence par format ;
- ouvrir `Remplissage > Volume net` pour modifier les volumes 100/250/400/500 mL ;
- ajouter un nouveau poste ;
- ajouter un nouveau paramètre avec specs initiales.

Les modifications sont écrites en base et auditées dans `config_audit`.

## Normes et alarmes

L'onglet `Normes` contient les repères utilisés dans l'outil : décret 78-166 pour les préemballages, ISO 7870-2 pour les cartes de Shewhart, ISO 22716, ISO 2859-1 et MSA/Gage R&R. Le tableau du décret est calculé depuis les formats et la TI configurée du paramètre `Volume net`.

L'onglet `Alarmes` liste les violations SPC ouvertes, acquittées et clôturées. Les alarmes sont créées automatiquement lors du calcul des cartes, puis documentables avec une cause et un commentaire.

## Simulation de soutenance

En rôle `Qualité`, ouvrir une carte puis utiliser le panneau `Simulation`.

Dérives disponibles :

- dérive progressive de moyenne ;
- dérive viscosité / pression ;
- usure lente ;
- saut brusque ;
- augmentation de dispersion ;
- point aberrant ;
- pic de défauts attributs.

Le même moteur SPC traite les mesures simulées et les mesures importées.

L'écran opérateur affiche aussi un état de ligne simulé : flacons en cours, flacons terminés, défauts détectés, cadence nominale et nombre de flacons par poste. Ces informations viennent de `/api/status` et du WebSocket, comme les états SPC.

La ligne ne mélange pas les formats : un seul format est actif à la fois. En rôle `Qualité`, changer le format déclenche un changement de série : la ligne passe à l'arrêt, la session de convoyeur simulée est vidée pour le nouveau format, puis l'utilisateur doit redémarrer la ligne explicitement.

Le remplissage exploite aussi un modèle de simulation pression-viscosité : la pression d'alimentation et la viscosité estimée alimentent le volume simulé avec une relation simplifiée `V ≈ nominal × (pression / pression_ref) / (viscosite / viscosite_ref)`. Cela permet de démontrer une dérive de viscosité ou une compensation pression insuffisante.

Le bouchonnage ne suit plus de présence/sens bouchon : il se concentre sur `Couple de serrage` et `Course verticale`. L'étiquetage ne suit plus une présence/nom d'étiquette ; il suit `Position X/Y`, `Orientation angulaire` et `Côte de l'étiquette`.

## Import CSV

En rôle `Qualité`, ouvrir `CSV`, choisir un fichier, puis mapper les colonnes. L'import accepte :

- un format par `format_id` ou `format_label` ;
- un paramètre par `parameter_id` ou `parameter_name` avec option `workstation_id` ;
- `value` pour les variables ;
- `defect_count` et `sample_size` pour les attributs ;
- `timestamp` optionnel.

Le fichier est validé avant insertion. En cas d'erreur, aucune ligne n'est importée.

## Tests

```bash
cd backend
source .venv/bin/activate
PYTHONPATH=. pytest
```

Les tests couvrent les limites Xbar-R, le cas Cpk bas unilatéral, une règle configurable de série du même côté de la cible, et les limites de carte p.

## Simplification assumée

Pour rester adapté à un projet étudiant, les migrations sont gérées par le modèle SQLAlchemy versionné au niveau application (`init_db`) et par l'audit de configuration. Pour une mise en production, l'étape suivante naturelle serait d'ajouter Alembic sans changer le modèle métier ni le moteur SPC.
