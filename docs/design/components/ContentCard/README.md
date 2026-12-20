# ContentCard

The one card used for every theme: an image on top, then a theme tag, a title and a one-line note.

| Part | Spec |
| --- | --- |
| Card | `surface` background, `radius-lg` (16px), 1px `border`, `shadow-md` |
| Image | 4:3 crop at the top, inherits the card's top corners |
| Stripe | 4px on the left edge of the image, in the theme color |
| Body | padding 16px (`space-4`), 8px between tag, title and note |
| Tag | see the Tag component |
| Title | `heading-3`: Fraunces 18/24, weight 500, `text` |
| Note | `card-note`: Inter 12/18, `text-2`, one or two lines |

The builder provides the image, title, note and theme. When an image is missing, show a plain `muted` block in the same 4:3 shape.

Example copy, in Danish:

| Theme | Title | Note |
| --- | --- | --- |
| Virale videoer | Hvalpen der lærte at vinke | Tre sekunder, der har gjort halvdelen af internettet glad. |
| Dansk mode | Havremel-strik er efterårets farve | Bløde lag og rolige toner fra Københavns gader. |
| Trending opskrifter | Kanelsnegle på 30 minutter | Søndagsbagning uden stress – og med ekstra kanel. |
| Interiør & hygge | Hjørnet, der skaber ro | Et lys, et tæppe og en god bog er alt, du behøver. |
| Trending musik | Vinylen er tilbage i stuen | Ugens mest delte playliste til lange morgener. |
| Weekendidéer | Picnic ved klitterne | Pak kurven, cyklen og en termokande kaffe. |
