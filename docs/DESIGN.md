# Architecture et critères d’acceptation du MVP

## Périmètre

Phoenix Rescue 0.1 est un CLI Python local et un proxy MCP stdio pour un serveur upstream. Il observe les messages JSON-RPC, identifie les erreurs de `tools/call`, rédige les erreurs sortantes et ajoute un runbook applicable. En mode `redact` par défaut, il ne modifie pas les réponses réussies. Le mode `strict` optionnel supprime au contraire tout le contenu amont des réponses corrélées à un `tools/call`, y compris les succès, et marque ces réponses `isError: true` pour rester compatible avec la validation des schémas de sortie du SDK.

## Composants

- `phoenix_rescue.catalog` : chargement et validation du catalogue JSON embarqué.
- `phoenix_rescue.redaction` : redaction des formes courantes de credentials dans les erreurs.
- `phoenix_rescue.diagnosis` : matching déterministe et construction du conseil.
- `phoenix_rescue.proxy` : relais stdio bidirectionnel asynchrone, sans réseau ni disque.
- `phoenix_rescue.cli` : commandes `diagnose`, `runbooks list`, `runbooks test` et `wrap`.
- `examples/broken_server.py` : serveur MCP synthétique pour la démonstration.
- `tests/` : tests unitaires et end-to-end avec le SDK MCP Python officiel.

## Garanties visées

- Pas de dépendance runtime hors bibliothèque standard.
- Pas de shell, d’exécution de runbook, de retry automatique, de télémétrie ou d’appel réseau.
- Pas d’arguments d’outils ni de résultats réussis écrits dans des logs.
- Les secrets synthétiques couverts par les motifs sont retirés des erreurs avant renvoi au client.
- En mode strict, les réponses corrélées sont reconstruites à partir de champs sûrs sans recopier le contenu amont ; stderr est remplacé par une notice constante.
- Le mode strict ne couvre ni la découverte, ni les notifications, ni les messages non corrélés, ni les arguments clients, ni les canaux auxiliaires ; il ne sandboxe pas l’upstream.
- Le catalogue et ses fixtures sont inclus dans le wheel.

## Critères vérifiables

1. `diagnose` lit une erreur depuis stdin et produit une sortie humaine ou JSON valide.
2. Le catalogue couvre au moins : outil inconnu, argument requis manquant, champ inconnu/schema drift, type invalide, authentification et rate limit.
3. Chaque runbook a au moins une fixture positive et une fixture négative ; `runbooks test` les exécute.
4. Une erreur sans correspondance retourne explicitement `matched: false` et ne fabrique pas de diagnostic.
5. Le proxy transmet `initialize`, `tools/list`, les notifications et les réponses réussies.
6. Les erreurs `isError: true` sont enrichies dans un bloc texte et dans `_meta`.
7. Les erreurs JSON-RPC sont enrichies dans `error.data` et leur message est redacted.
8. Un test end-to-end utilise un client du SDK MCP officiel contre le proxy et un vrai serveur MCP synthétique.
9. Les secrets synthétiques testés ne réapparaissent ni dans la réponse cliente ni dans stderr.
10. Lint, typage, tests, build du wheel et installation dans un environnement vierge passent réellement.
11. La démonstration documentée est exécutée depuis le wheel installé, pas seulement depuis les sources.
12. Des canaris opaques, 250 structures Unicode fuzzées et des entrées stderr arbitraires ne réapparaissent pas dans les réponses strictes corrélées.
13. Le client MCP officiel accepte les réponses strictes pour un succès texte, un succès structuré et une erreur, tous marqués `isError: true` après suppression.

## Limites volontaires

- Un seul upstream stdio par processus.
- Pas de HTTP, redémarrage automatique, exécution de correctifs ou preuve d’état externe.
- « Testé par fixtures » signifie que le matching et le contrat sont rejoués ; cela ne prouve pas qu’un correctif résout tous les environnements.
- La redaction par motifs est une protection supplémentaire. Le mode strict fournit une suppression fail-closed dans son périmètre explicite, pas une garantie DLP universelle ; voir `docs/DLP.md`.
