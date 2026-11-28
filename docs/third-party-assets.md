# Сторонние frontend assets

Web-интерфейс не загружает HTMX или Plotly из CDN при обычной работе. Файлы хранятся локально в `src/observatory/web/static/vendor` и отдаются с теми же origin и CSP `script-src 'self'`.

| Asset | Версия | Источник | SHA-256 | Лицензия |
|---|---|---|---|---|
| `htmx.min.js` | htmx.org 2.0.4 | <https://cdn.jsdelivr.net/npm/htmx.org@2.0.4/dist/htmx.min.js> | `e209dda5c8235479f3166defc7750e1dbcd5a5c1808b7792fc2e6733768fb447` | Zero-Clause BSD, `vendor/htmx-LICENSE` |
| `plotly-basic.min.js` | plotly.js-dist-min 4.3.0 | <https://registry.npmjs.org/plotly.js-dist-min/-/plotly.js-dist-min-4.3.0.tgz>, файл `package/plotly.min.js` | `aae4d8a38474c54013bdf0050847cf3835de7eccbf4c8779fcd26e250dadb9bb` | MIT, `vendor/plotly-LICENSE` |

Plotly 4.3.0 размещает browser bundle в корне npm package, а не в `dist/`. Поэтому артефакт извлечён из официального npm tarball; это не кастомная сборка.

При обновлении необходимо:

1. Указать точную версию и официальный URL.
2. Повторно вычислить SHA-256 и обновить таблицу.
3. Обновить LICENSE, если изменился.
4. Запустить HTML/Playwright tests и проверить CSP без добавления `unsafe-inline` для scripts.
