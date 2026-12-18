# Design asset sources

Original visual reference: [maritimecybersecurity.nl](https://maritimecybersecurity.nl/). Public design elements were examined and saved on **2026-10-21**.

The local copy reproduces the main map screen: header, logo, search, filters, menu, zoom and layer controls. Structure, principal dimensions, colors and spacing were checked against the public [main.css](https://maritimecybersecurity.nl/css/main.css) and [map.css](https://maritimecybersecurity.nl/css/map.css) files. The interface implementation was written locally in React.

Original public design elements are retained in `public/assets/img/`:

- `logo.png`, `search.png`, `Funnel.png`;
- `layer_top.svg`, `layer_bottom.svg`, `plus.svg`, `minus.svg`;
- `icons/Map_Icon.png`, `icons/Map_Icon_Selected.png`;
- `icons/List_icon.png`, `icons/List_icon_selected.png`;
- `icons/info_icon.png`, `icons/info_icon_Selected.png`;
- `icons/Plus_icon.png`, `icons/Plus_icon_selected.png`;
- `markers/Boat.png` — future marker styling, without incident records;
- `favicons/apple-touch-icon.png`, `favicons/favicon-16x16.png`, `favicons/favicon-32x32.png`.

Original image addresses follow the form `https://maritimecybersecurity.nl/img/<path>`. Local Cera Round Pro fonts (400, 500, 700) in `public/assets/fonts/` were obtained from the public [CDNFonts stylesheet](https://fonts.cdnfonts.com/css/cera-round-pro) used by the original site. Marks and logos belong to their respective rights holders.

The original backend data, incident database, original API keys and analytics were not copied. By default there are no records or demonstration markers. Data is supplied only by the separately configured `VITE_API_BASE_URL`.

Google Maps is connected only with the developer's own key. Without it, OpenStreetMap supplies the road layer and Esri World Imagery supplies the satellite layer; labels, cartographic styling and detail differ from the reference site. Provider attribution is displayed on the map.

**List view**, **Info** and **Report** open local panels in this prototype. These are limited development panels, not exact copies of the corresponding pages on the original site. The main replication scope is the map screen; report submission is not connected yet.
