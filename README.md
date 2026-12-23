# Midrag – bot de disponibilité automatique

Petit robot qui repointe automatiquement ton statut de disponibilité sur
Midrag (bizn.midrag.co.il) selon un planning que tu définis, pour ne plus
avoir à cliquer toutes les heures.

## Comment ça marche

- `midrag_bot/config.yaml` : tu y définis des plages par **date précise**
  (pas de récurrence hebdomadaire — chaque jour se règle individuellement)
  avec heure de début/fin et le mode voulu (`now` = disponible maintenant,
  `today` = disponible aujourd'hui, `tomorrow` = disponible demain,
  `unavailable` = pas disponible).
- `midrag_bot/bot.py` : à chaque exécution, regarde l'heure actuelle, la
  compare à `config.yaml`, et si on est dans une plage active, appelle
  l'API Midrag (`SetSliderStatus`) pour repointer le niveau correspondant
  — ce qui remet à zéro le décompte avant expiration côté Midrag.
- `.github/workflows/midrag-availability.yml` : fait tourner `bot.py`
  automatiquement toutes les 15 minutes via GitHub Actions — pas besoin de
  garder un téléphone ou un ordinateur allumé.

### Pourquoi pas une connexion 100% automatique ?

Midrag exige un code reçu par SMS à chaque connexion (téléphone + n°
d'entreprise + code SMS → token). Ce code ne peut pas être récupéré par le
bot : il faut le taper. Le bot utilise donc le **token** que Midrag délivre
après la connexion, valable environ un mois, et le renouvellement se fait
en un tap depuis la page (voir ci-dessous) : **une fois par mois**, au lieu
de pointer toutes les heures.

## Mise en place

### 1. Renouveler ton token Midrag (~1x/mois, au téléphone)

Sur la page de configuration, carte « Renouveler le token Midrag » :

1. **Une seule fois** : tape ton code fournisseur, ton téléphone et ton n°
   d'entreprise, puis « Activer le renouvellement ». Ils vont dans les
   secrets chiffrés du repo, avec une copie du jeton GitHub de la page (un
   workflow ne peut pas écrire un secret avec son propre jeton).
2. **Chaque mois** : « Renouveler le token » → Midrag t'envoie un SMS → tu
   tapes les 6 chiffres → « Valider ». Si tu quittes la page pour lire le
   SMS, elle te remet directement sur la saisie du code.

Derrière, le workflow `midrag-renew.yml` (script `midrag_bot/renew.py`) fait
les 3 appels de connexion Midrag (`Account/Login` → `SendCode` → `Token`)
côté serveur, ce qu'un navigateur ne peut pas faire (CORS). Si Midrag change
sa connexion et que ça échoue, la page affiche le lien du run en échec.

### 2. Secret GitHub

Le token vit dans le secret `MIDRAG_TOKEN` du repo ; le renouvellement de la
section 1 l'écrit tout seul (chiffré dans ton navigateur puis envoyé via
l'API, jamais écrit dans le repo ni conservé par la page). Le jeton GitHub
de la page doit avoir la permission `Secrets: Read and write`. Écriture à la
main possible : `Settings` → `Secrets and variables` → `Actions` → secret
`MIDRAG_TOKEN`.

### 3. Planning — page de configuration

La page principale ne montre que le calendrier : un bloc par jour, avec ses
créneaux côte à côte (une couleur par mode) et un bouton « + Créneau ».
Tout le reste est dans le menu ☰ : État du bot, Renouveler le token,
Notifications, Réglages (fréquence, alertes, heure du rappel, secteur),
Connexion. La pastille en haut (« ✔ Bot actif », « 🔑 Token à renouveler »,
« ⚠️ Bot bloqué ») donne l'état d'un coup d'œil ; toucher la pastille ouvre
« État du bot ».

Une page dédiée (`docs/index.html`, hébergée via GitHub Pages) permet de
régler le planning — jour par jour, par vraies dates (aujourd'hui,
demain, etc., calées sur le fuseau Asia/Jerusalem) — et la cadence de
réactualisation, sans toucher au YAML à la main :

1. Active GitHub Pages : `Settings` → `Pages` → Source = "Deploy from a
   branch" → branche `claude/midrag-availability-automation-fn3mav` →
   dossier `/docs` → Save. L'URL de la page apparaît en haut de cet écran
   après quelques instants (souvent `https://<owner>.github.io/Midrag/`).
2. Crée un jeton d'accès GitHub scopé à ce seul repo : `Settings` (de ton
   compte) → `Developer settings` → `Personal access tokens` →
   `Fine-grained tokens` → `Generate new token`. Repository access :
   uniquement `Midrag`. Permissions : `Contents: Read and write`,
   `Actions: Read and write` (bouton "Lancer maintenant" et affichage de
   la dernière exécution), `Secrets: Read and write` (renouvellement du
   token Midrag depuis la page) et `Issues: Read-only` (affichage de
   l'alerte quand le bot est bloqué).
3. Ouvre la page GitHub Pages sur ton téléphone, colle ce jeton (il reste
   stocké uniquement dans ton navigateur), et règle ton planning +
   cadence directement depuis le calendrier. "Enregistrer" pousse les
   changements sur GitHub à ta place.

Cette page réécrit entièrement `config.yaml` et la ligne de cadence du
workflow à chaque sauvegarde — évite de les éditer à la main en dehors de
la page si tu veux garder tes changements.

### Ma semaine et Shabbat automatique

En haut de la page, carte « Ma semaine » :

- **Tout le temps, par défaut** : le mode appliqué à toute heure sans créneau
  daté (`weekly_mode` dans `config.yaml`). Avec « Dispo maintenant », plus
  besoin de remplir chaque jour ; le calendrier ne sert qu'aux exceptions.
- **🕯️ Shabbat automatique** (`shabbat:`) : « pas dispo » de *J'arrête avant
  l'entrée* (2h30 par défaut) avant l'allumage des bougies jusqu'à *Je reprends
  après la sortie* (2h par défaut) après la havdala, avec les fêtes si coché.
  Horaires officiels de la ville choisie (Netanya par défaut) via l'API
  publique Hebcal, recalculés chaque semaine (été/hiver automatique). Si Hebcal
  ne répond pas, `midrag_bot/shabbat.py` calcule Shabbat localement (bibliothèque
  `astral`, même convention : 1 min d'écart).

Priorité dans le bot : Shabbat/fêtes (toujours « pas dispo ») > créneau daté >
semaine type. La carte montre le prochain arrêt et la reprise, et chaque jour
concerné est marqué 🕯️ dans le calendrier. Tests :
`python -m unittest midrag_bot/test_shabbat.py`.

### 4. C'est tout

Le workflow tourne ensuite tout seul toutes les 15 minutes. Onglet
`Actions` du repo pour voir l'historique des exécutions.

### Quand le bot est bloqué

Le job Actions **ne passe pas au rouge** quand le bot ne peut rien faire
(token expiré ou rejeté, API Midrag en panne) : à raison d'une exécution
tous les quarts d'heure, GitHub envoyait une centaine de mails par jour
pour un seul et même problème. À la place, le bot ouvre **une** issue
`⚠️ Bot Midrag : la disponibilité n'est plus maintenue`, qui décrit le
problème et se referme toute seule dès qu'une exécution repasse au vert.

Donc : un mail d'issue = le bot est arrêté, il faut renouveler le token.
La carte "État du bot" de la page de configuration montre la même
information (dernière exécution, alerte en cours, date d'expiration du
token).

### Quand GitHub n'attribue pas de runner

Parfois (incident GitHub Actions) un run reste en file sans qu'aucune étape
ne s'exécute, puis finit « failure » après ~15 min avec un mail à la clé —
alors que le code du bot n'est pas en cause. Le workflow a donc un groupe
`concurrency` (le ping le plus récent remplace celui qui attend : annulé,
sans mail) et un `timeout-minutes: 5`. Dans le bot, un timeout/5xx de Midrag
est réessayé 3 fois avant de signaler une panne.

### Quand le planning arrive à sa fin

Le planning est daté jour par jour : une fois la dernière date passée, le
bot continue de tourner, les exécutions restent vertes, mais il ne
repointe plus rien — et la disponibilité s'arrête sans que personne ne le
voie. Le bot ouvre donc **une** issue `📅 Bot Midrag : le planning arrive
à sa fin` quand la dernière date configurée est à moins de
`planning_alert_days` jours (2 par défaut, réglable depuis la page), ou
quand il n'y a plus rien du tout. Elle se referme dès que le planning est
rempli. Un jour réglé sur « pas disponible » compte comme configuré : se
mettre volontairement hors ligne ne déclenche pas d'alerte.

### Installer l'application et recevoir les notifications

La page est une appli installable (PWA) : dans Chrome sur Android, bouton
« 📲 Installer l'application » en haut de la page, ou menu ⋮ → « Installer
l'application ». Elle s'ouvre alors comme une appli, sans barre d'adresse.

Carte « Notifications sur ce téléphone » → « Activer les notifications »,
puis « Envoyer une notification test » pour vérifier. Tu reçois ensuite :

- **un rappel par jour**, à l'heure réglée (« Heure de la notification de
  rappel », 9h00 par défaut, heure d'Israël), pendant les
  `token_alert_days` jours avant l'expiration du token, puis tous les jours
  tant qu'il n'est pas renouvelé ;
- **une alerte** quand le bot se bloque (token expiré ou rejeté).

Toucher la notification ouvre la page sur le bouton de renouvellement. Les
issues GitHub restent en parallèle, comme filet de sécurité.

Sous le capot : le service worker `docs/sw.js` affiche les notifications ;
la page crée à la première activation une paire de clés VAPID (la privée
dans le secret `VAPID_PRIVATE_KEY`, la publique dans
`midrag_bot/push_public_key.txt`) et range l'abonnement du téléphone dans le
secret `WEBPUSH_SUBSCRIPTION`. Le bot signe et chiffre ses envois
(`midrag_bot/push.py`, bibliothèque `pywebpush`). Un seul appareil reçoit les
notifications à la fois : le dernier activé. Pas pris en charge sur iPhone.

### Rappel dans l'agenda Google (depuis le 23 déc. 2026)

Les notifications de la page (raccourci web) n'arrivent pas toujours sur le
téléphone de Raphaël : le 22 déc. 2026 le token a expiré sans alerte. En
attendant un canal fiable (WhatsApp ou Telegram, à décider), deux rappels sont
posés dans son agenda Google (r.nabet26) pour le token actuel, qui expire le
22/01/2027 à 11:34 : le 19/01 à 9h00 et le 22/01 à 8h00. Raphaël a choisi l'agenda
Google comme canal (23 déc.) : la tâche planifiée Claude « Rappels agenda token
Midrag » (`trig_01MBegNbGdF4o7DQAZjepseV`, chaque dimanche 11:17, Israël) lit
`token_status.json` et crée les deux rappels du token en cours s'ils manquent,
ou une alerte « token expiré ». Elle a besoin du connecteur Google Calendar
attaché à la tâche (https://claude.ai/code/routines/trig_01MBegNbGdF4o7DQAZjepseV).

### Avant que le bot soit bloqué

La date d'expiration du token est connue à l'avance : inutile d'attendre
que la disponibilité décroche pour prévenir. Quand il reste moins de
`token_alert_days` jours (3 par défaut, réglable depuis la page de
configuration — "Prévenir avant l'expiration du token"), le bot t'envoie le
rappel push quotidien (voir plus haut) et ouvre **une** issue `🔑 Bot Midrag : le token Midrag expire bientôt`, muette
ensuite comme celle de panne, et refermée automatiquement dès que le
token est renouvelé.

## ⚠️ Point d'attention

Automatiser des actions sur une plateforme tierce peut être contraire à
ses conditions d'utilisation (beaucoup de plateformes de mise en relation
interdisent les bots pour éviter de fausser l'attribution des missions).
C'est ton compte et ta décision, mais vérifie les CGU de Midrag et reste
conscient du risque (suspension de compte) avant d'activer ça en continu.
