# Frontend assets and attribution

The original MCAD map prototype used [maritimecybersecurity.nl](https://maritimecybersecurity.nl/) as its visual reference on 21 October 2026. The team compared the header, navigation, search, filters, map controls, sizes, colors and spacing with the public [main stylesheet](https://maritimecybersecurity.nl/css/main.css) and [map stylesheet](https://maritimecybersecurity.nl/css/map.css). The application UI is implemented locally in React. The December redesign uses a text wordmark on the reviewed main branch.

## Image and font provenance

The following public design assets are stored under [public/assets/img](../public/assets/img/). The original image paths follow the pattern `https://maritimecybersecurity.nl/img/<path>`.

| Purpose | Relative files |
| --- | --- |
| Search and filters | `search.png`, `Funnel.png` |
| Layers and zoom | `layer_top.svg`, `layer_bottom.svg`, `plus.svg`, `minus.svg` |
| View selectors | `icons/Map_Icon.png`, `icons/Map_Icon_Selected.png`, `icons/List_icon.png`, `icons/List_icon_selected.png` |
| Information and add controls | `icons/info_icon.png`, `icons/info_icon_Selected.png`, `icons/Plus_icon.png`, `icons/Plus_icon_selected.png` |
| Marker artwork | `markers/Boat.png` |
| Browser icons | `favicons/apple-touch-icon.png`, `favicons/favicon-16x16.png`, `favicons/favicon-32x32.png` |

The local Cera Round Pro font files at weights 400, 500 and 700 came from the [CDNFonts stylesheet](https://fonts.cdnfonts.com/css/cera-round-pro) used by the reference site. Names and logos belong to their respective owners. The [October design review](../design-qa.md) records the prototype as it appeared at that time.

## Map layers and data

The road map uses OpenStreetMap. The satellite layer uses Esri World Imagery. Each displays its provider attribution. A custom build can use a developer-supplied Google Maps key. Labels, detail and styling vary by provider.

The reference site provided design assets only. MCAD loads incidents from its own configured API, which defaults to the same-origin `/api`. The frontend includes no copy of the reference site's backend, incident database, credentials, analytics or sample incident markers. The historical prototype had local list, information and report panels. The [current frontend guide](../README.md) describes the map, list, incident details and authenticated editorial workspace.
