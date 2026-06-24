# Déploiement pour partager l'application

Objectif : obtenir une URL publique pour l'interface opérateur/qualité et une URL publique pour l'API.

## 1. Mettre le projet sur GitHub

Créer un dépôt GitHub, puis pousser le dossier complet `application pour ligne`.

## 2. Déployer le backend FastAPI sur Render

Option simple : utiliser le fichier `render.yaml` à la racine du dépôt.

Render doit créer le service `spc-savon-api` avec :

- Root directory : `backend`
- Build command : `pip install -r requirements.txt`
- Start command : `uvicorn app.main:app --host 0.0.0.0 --port $PORT`

Après déploiement, Render donne une URL du type :

```text
https://spc-savon-api.onrender.com
```

Tester :

```text
https://spc-savon-api.onrender.com/api/health
```

La réponse attendue est :

```json
{"status":"ok"}
```

## 3. Déployer le frontend React/Vite sur Vercel

Créer un nouveau projet Vercel depuis le même dépôt GitHub.

Réglages :

- Root directory : `frontend`
- Framework : Vite
- Build command : `npm run build`
- Output directory : `dist`

Ajouter la variable d'environnement :

```text
VITE_API_BASE=https://spc-savon-api.onrender.com
```

Remplacer l'URL par l'URL réelle de Render.

## 4. Autoriser Vercel côté backend

Quand Vercel donne l'URL finale, par exemple :

```text
https://application-spc.vercel.app
```

Retourner sur Render, ouvrir le service backend, puis ajouter/modifier :

```text
SPC_CORS_ORIGINS=https://application-spc.vercel.app,http://localhost:5173,http://127.0.0.1:5173
```

Redéployer le backend après modification.

## 5. Partager

Partager uniquement l'URL Vercel aux amis :

```text
https://application-spc.vercel.app
```

Le backend Render reste utilisé en arrière-plan par l'interface.

## Note importante

La base SQLite est suffisante pour une démonstration. Sur un hébergement gratuit sans disque persistant, les données peuvent être réinitialisées lors d'un redéploiement ou redémarrage. Pour une soutenance ou une démo, cela reste adapté.
