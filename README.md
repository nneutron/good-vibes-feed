# Good Vibes Feed

En rolig app med kun glade, sjove trends. Hver mandag henter en lille robot (GitHub Actions) ugens trending videoer fra YouTube og Instagram, sorterer alt det triste og larmende fra og lægger resten i appen. Du får også et Excel-ark med alle videoerne, sorteret efter flest visninger. Alt kører gratis.

Det tekniske er sat op. Du skal kun gøre de seks ting herunder, én gang.

## Det skal du gøre

### 1. Lav en YouTube-nøgle
1. Gå til [console.cloud.google.com](https://console.cloud.google.com) og log ind med din Google-konto.
2. Lav et nyt projekt, fx "Good Vibes".
3. Søg efter **YouTube Data API v3** og tryk **Aktivér**.
4. Gå til **API'er og tjenester > Loginoplysninger > Opret loginoplysninger > API-nøgle**.
5. Kopiér nøglen og gem den et sikkert sted et øjeblik.

Det er gratis og kræver intet betalingskort. Hvis Google viser et banner om en gratis prøveperiode eller betaling, kan du bare lukke det.

### 2. Lav en Gemini-nøgle
1. Gå til [aistudio.google.com/apikey](https://aistudio.google.com/apikey).
2. Tryk **Create API key** og kopiér nøglen.

### 3. Lav en Apify-nøgle (til Instagram)
1. Opret en gratis konto på [apify.com](https://apify.com). Der skal ikke bruges betalingskort.
2. Gå til **Settings > API & Integrations** og kopiér din **Personal API token**.

Den gratis plan giver 5 dollars forbrug om måneden, og det rækker til en ugentlig kørsel. Hvis Instagram-delen en uge ikke virker, kører feedet videre med YouTube.

### 4. Læg de tre nøgler ind i GitHub
1. Åbn repoet på GitHub og gå til **Settings > Secrets and variables > Actions**.
2. Tryk **New repository secret**. Navn: `YOUTUBE_API_KEY`, værdi: din YouTube-nøgle. Gem.
3. Gør det samme med `GEMINI_API_KEY` og din Gemini-nøgle.
4. Og med `APIFY_TOKEN` og din Apify-nøgle.

Nøglerne ligger kun dér. De kommer aldrig ind i koden.

### 5. Gør repoet offentligt og slå GitHub Pages til
GitHub Pages er kun gratis, når repoet er offentligt. Der ligger ingen nøgler eller private data i koden.
1. **Settings > General**, helt nederst under **Danger Zone**: **Change visibility > Make public**.
2. **Settings > Pages**: under **Source** vælger du **GitHub Actions**.

### 6. Hent de første trends
1. Gå til fanen **Actions**, vælg **Good Vibes pipeline** og tryk **Run workflow**.
2. Efter et par minutter står adressen på din app under **Settings > Pages**. Åbn den på telefonen og vælg **Føj til hjemmeskærm**.

Derefter opdaterer feedet sig selv hver mandag morgen.

## Godt at vide

Excel-arket ligger nederst i appen under **Hent alle videoer som Excel-ark**. Det viser alle hentede videoer med visninger, likes, kommentarer og delinger, og om videoen kom med i feedet eller hvorfor ikke. Delinger findes kun for Instagram og kun når Apify har tallet.

Likes, gemte og skjulte kort gemmes kun i din egen browser.

Hvis Gemini-modellen skifter navn, kan du sætte en variabel under **Settings > Secrets and variables > Actions > Variables** med navnet `GEMINI_MODEL`. Standard er `gemini-3.1-flash-lite`.

Test uden nøgler: `python pipeline/run.py --mock --dry-run`.
