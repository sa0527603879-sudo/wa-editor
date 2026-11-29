# Font licensing for the editor (research 2026-11-29)

Rule: a font enters the engine only if its licence allows (1) installation on a server for automated rendering,
(2) commercial use in rendered video, (3) use inside an AI-driven system (the AI picks fonts and sets text).
Training models on fonts is not planned. No purchases without the owner's approval.

## In the engine now
46 families from Google Fonts via npm `@fontsource/*`, all **SIL OFL 1.1** (licence field read from the npm
registry and recorded per font in `fonts.verified.json`). OFL places no field-of-use limit: server rendering,
commercial output and AI-driven use are allowed; only selling the font files on their own is not.
36 support Hebrew, 10 are Latin-only partners for English.
Several are by Israeli designers or foundries: Heebo (Oded Ezer / Ezer Type House), Assistant and Fredoka (Hafontia),
Alef (Hagilda), Frank Ruhl Libre (Fontef), Secular One / Suez One / Miriam Libre (Michal Sahar),
Bellefair (Liron Lavi Turkenich), Karantina (Rony Koch), Amatic SC (Ben Nathan), Gveret Levin (AlefAlefAlef, OFL).

## Excluded, and why
- **AlefAlefAlef (AAA) and Fontimonim**: their EULA (updated 02.10.2026, read from search excerpts; the site was
  blocked for direct reading) forbids, without prior written consent, using the fonts *or outputs made with them*
  to train, develop, test or tune AI models or systems, and forbids feeding fonts as input to create new designs.
  A carve-out reportedly allows AI-featured tools to edit, display or produce works. Their free fonts use AAA's own
  free licence, which does not grant server use. The desktop licence excludes servers.
  Verdict: free AAA fonts out (except Gveret Levin, which is OFL). Paid AAA fonts only with an app or
  broadcast-dynamic licence **and** written confirmation from AAA covering an AI-driven rendering service.
- **Other Israeli foundries** (Fontbit, Fontype, Masterfont, Fontshok, Hagilda retail, Hafontia BN, Ezer retail, Pasim):
  paid, or free terms that do not mention servers. None found with an AI clause, but none grant server/automated
  use for free. Each needs a purchase with an app/broadcast/server tier, so owner approval first.
- **Culmus** (GPL-2 with font exception, usually): allowed in principle; not installed yet (`apt-get install fonts-culmus`
  when the apt mirror is reachable). Check each family's LICENSE before adding.
- **Rubik effect faces** beyond three samples: allowed by licence, left out for high slop risk.

## Candidates to propose for purchase (owner decision; prices not obtained)
| Family | Foundry | Tier needed | AI-driven use |
|---|---|---|---|
| Ploni, Mugrabi, Karma | AlefAlefAlef | App + broadcast-dynamic | Needs written consent |
| Haim Classic, Mixtape | Fontimonim | App or broadcast | Same as AAA |
| Popper, Cooperative | Hafontia | App (custom deal) | No clause found; ask |
| Ruchama, Mitznefet, Abir | Fontbit | App | Unknown; ask |
| Broadcast families | Hagilda | Broadcast (Israeli TV ads = base ×3) | No clause found; ask |

## Not yet verified directly
The nd-design.co.il article and the foundry sites were blocked in this environment. The full list from the article and
exact foundry terms must be re-checked from the live pages before any purchase.
