# Good Vibes Feed

En rolig ugentlig udgave af de bedste videoer og opslag fra Instagram-konti, du selv vælger, delt op i Satire, Dansk mode, Opskrifter og Spisesteder. Hver mandag henter en lille robot (GitHub Actions) ugens opslag, sorterer det larmende fra og lægger resten i appen, hvor videoerne spiller direkte på siden. Feedet har en slutning, så du bliver færdig. Du får også et Excel-ark med alle opslagene, sorteret efter flest visninger. Alt kører gratis.

Det tekniske er sat op. Du skal kun gøre de fem ting herunder, én gang.

## Det skal du gøre

### 1. Lav en Gemini-nøgle
1. Gå til [aistudio.google.com/apikey](https://aistudio.google.com/apikey) og log ind med din Google-konto.
2. Tryk **Create API key** og kopiér nøglen.

Gemini er den AI, der sorterer de triste og larmende videoer fra. Den er gratis og kræver intet betalingskort.

### 2. Lav en Apify-nøgle
1. Opret en gratis konto på [apify.com](https://apify.com). Der skal ikke bruges betalingskort.
2. Gå til **Settings > API & Integrations** og kopiér din **Personal API token**.

Den gratis plan giver 5 dollars forbrug om måneden, og det rækker til en ugentlig kørsel.

### 3. Læg de to nøgler ind i GitHub
1. Åbn repoet på GitHub og gå til **Settings > Secrets and variables > Actions**.
2. Tryk **New repository secret**. Navn: `GEMINI_API_KEY`, værdi: din Gemini-nøgle. Gem.
3. Gør det samme med `APIFY_TOKEN` og din Apify-nøgle.

Nøglerne ligger kun dér. De kommer aldrig ind i koden.

### 4. Gør repoet offentligt og slå GitHub Pages til
GitHub Pages er kun gratis, når repoet er offentligt. Der ligger ingen nøgler eller private data i koden.
1. **Settings > General**, helt nederst under **Danger Zone**: **Change visibility > Make public**.
2. **Settings > Pages**: under **Source** vælger du **GitHub Actions**.

### 5. Hent de første trends
1. Gå til fanen **Actions**, vælg **Good Vibes pipeline** og tryk **Run workflow**.
2. Efter et par minutter står adressen på din app under **Settings > Pages**. Åbn den på telefonen og vælg **Føj til hjemmeskærm**.

Derefter opdaterer feedet sig selv hver mandag morgen.

## Godt at vide

Kontoerne står i `pipeline/accounts.txt` under hver kategori. Excel-arket ligger nederst i appen under **Hent ugens liste som Excel-ark**. Det viser alle hentede opslag med type, tekst, visninger, likes, kommentarer og delinger, og om opslaget kom med i feedet eller hvorfor ikke. Delinger står der kun, når Apify har tallet.

Hvis Apify en uge ikke kan hente noget, bliver sidste uges feed liggende, og du får en mail fra GitHub om, at kørslen fejlede.

Gemte opslag ligger kun i din egen browser. Videoer og billeder ligger på siden den uge, opslaget er med; teksten bliver i dine gemte.

Videoer og billeder bliver lagt på en separat gren i repoet, der hedder `media`. Den bliver skiftet ud hver uge, så repoet ikke vokser.

Hvis Gemini-modellen skifter navn, kan du sætte en variabel under **Settings > Secrets and variables > Actions > Variables** med navnet `GEMINI_MODEL`. Standard er `gemini-3.1-flash-lite`.

Test uden nøgler: `python pipeline/run.py --mock --dry-run`.
