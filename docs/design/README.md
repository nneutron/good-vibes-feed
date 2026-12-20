# Good Vibes Feed — designguide v2

En rolig, moderne app til ugens bedste videoer og opslag. Den skal føles som at slå op i et godt magasin søndag morgen, ikke som at scrolle i en app, der vil have din opmærksomhed. Den har en begyndelse og en slutning.

Fire ord styrer alle valg: **Roligt, luftigt, ærligt, færdigt.**

Roligt betyder dæmpede naturfarver, ingen tal, der presser, og ingen blinkende ting. Luftigt betyder store marginer, få elementer pr. skærm og ét fokus ad gangen. Ærligt betyder ingen likes, ingen visningstal i appen og ingen skjulte algoritmer: brugeren kan se, hvorfor noget er med. Færdigt betyder, at feedet slutter, og at slutningen er en god ting.

Denne guide erstatter v1 (Lovable-PDF'en). Værdierne står i `tokens.json` og skal kopieres præcist.

## Sprog og tone

Al tekst er på dansk. Kort, varm og hverdagsagtig, som en ven, der viser dig noget godt. Ingen udråbstegn, ingen hastværk, ingen tal, der skaber pres.

| Godt | Undgå |
| --- | --- |
| God søndag. Her er ugens udvalg. | Du har 12 nye videoer! |
| Det var alt for denne uge. | Indlæs flere |
| Gem til senere | Like, del, følg |

## Farver

Lyse, varme neutrale toner i lys tilstand og en dyb, blød nat i mørk tilstand. Appen følger telefonens indstilling (`prefers-color-scheme`).

**Accent** (Skov #3F5E4C, i mørk tilstand Salvie #A9C7B2) er den eneste accentfarve. Den bruges én gang pr. visning: på den valgte kategori, på hovedknappen i en åben video, og på et gemt bogmærke.

Hver kategori har én farve. Den bruges kun til en lille prik og kategoriens navn, aldrig som stor flade.

| Kategori | Token | Lys | Mørk |
| --- | --- | --- | --- |
| Satire | `cat-satire` | #5E5A86 Lavendel | #B9B4E0 |
| Dansk mode | `cat-mode` | #8E5550 Rosé | #E2B3AE |
| Opskrifter | `cat-opskrifter` | #62702F Oliven | #CBD49A |
| Spisesteder | `cat-spisesteder` | #7A5A1E Okker | #E0C083 |
| Virale videoer | `cat-videos` | #3F5E4C Salvie | #A9C7B2 |

Al tekst består 4,5:1 i begge tilstande.

## Typografi

Overskrifter bruger **Fraunces** i vægt 400, så de føles bløde og ikke råber. Brødtekst og knapper bruger **Inter**. Begge hentes fra Google Fonts. Hold linjer under 60 tegn.

| Stil | Skrift | Størrelse / linjehøjde | Vægt |
| --- | --- | --- | --- |
| display | Fraunces | 40 / 46, −0,02em | 400 |
| heading-1 | Fraunces | 28 / 34 | 400 |
| heading-2 | Fraunces | 22 / 28 | 400 |
| heading-3 (korttitel) | Fraunces | 19 / 25 | 400 |
| body-lg | Inter | 17 / 26 | 400 |
| body | Inter | 15 / 23 | 400 |
| meta | Inter | 13 / 18 | 500 |
| label | Inter | 12 / 16, 0,06em, versaler | 600 |
| button | Inter | 16 / 20 | 600 |

## Knapper og berøring

Alt, man kan trykke på, er mindst 48 px højt (`tap-min`). Knapper har altid tekst, eventuelt med et ikon foran. Ingen ikon-knapper uden tekst, undtagen Luk (✕) øverst i et ark, som har en skjult tekst for skærmlæsere.

| Knap | Udseende |
| --- | --- |
| Primær | `accent` fyld, `on-accent` tekst, `radius-full`. Højst én pr. visning |
| Rolig | `muted` fyld, `text` tekst, `radius-full` |
| Kategori-pille | Inaktiv: `muted` fyld. Aktiv: `accent` fyld og `on-accent` tekst |

Der er kun én handling på et kort: **Gem**. Hele kortet åbner videoen. Der er ingen like-knap og ingen skjul-knap.

## Layout

**Mobil (390 × 844):** én kolonne, 24 px sidemargin. Øverst står ugens nummer som label, en hilsen i `display` og én linje intro. Under den ligger kategoribaren, som bliver stående øverst, når man scroller. Så kommer kortene. Feedet slutter med en rolig afslutning: "Det var alt for denne uge."

**Tablet:** én kolonne, højst 560 px bred, centreret.

**Desktop (1440 × 900):** indhold højst 1080 px, tre kolonner, 32 px mellem kortene.

## Kort

Reels er lodrette, så billedet er **4:5** (ikke 4:3), med `radius-lg` på alle hjørner og ingen ramme. Nederst til venstre i billedet sidder et lille rundt mærke: en play-trekant for video, to firkanter for flere billeder, intet for ét billede. Under billedet: en metalinje med skaberen og dagen, så opslagets egen tekst fra Instagram i `heading-3`, højst tre linjer. Der er ingen opsummering og ingen underrubrik. Til højre for metalinjen sidder Gem-knappen. Kort har ingen skygge og ingen baggrund: de hviler direkte på siden.

Mangler billedet, vises en `muted` flade i samme form med kategoriens prik i midten.

## Afspiller

Et tryk på et kort åbner opslaget i et ark, der fylder hele skærmen på mobil og er centreret på desktop (`reading-max`, `radius-xl`, `shadow-lg`, `scrim` bagved). Øverst til højre: Luk. Videoer spiller direkte i arket med lyd og almindelige kontroller. Flere billeder ligger side om side og swipes; på desktop er der pile, og en lille tæller viser 1 / 5. Under mediet står hele opslagets tekst i `body-lg`. Nederst to knapper ved siden af hinanden: **Gem** (rolig) og **Næste** (kant), så man kan se ugens udvalg i ro uden at gå tilbage. Appen sender aldrig brugeren videre til Instagram.

## Bevægelse

Langsom og blød: `280ms cubic-bezier(0.2, 0.8, 0.2, 1)` for alle overgange. Arket glider 24 px op og toner frem. Intet hopper, intet blinker, ingen autoplay i feedet. Med Reduce Motion slået til er der ingen bevægelse.

## Billeder

Billeder og videoer er skabernes egne. Appen gemmer en lille kopi (billeder 720 til 1080 px, video 540 px) ved hver ugentlig kørsel, så de spiller på siden og ikke forsvinder, når Instagrams links udløber. Kopierne ligger kun på siden den uge, opslaget er med. Et gemt opslag beholder teksten, og arket siger roligt, at billederne er væk.
