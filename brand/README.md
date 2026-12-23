# CRE-actor Foundry

![Reactor icon](icon-192.png)

Use **CRE-actor Foundry** in headings and **CRE-actor** where space is limited. Keep the capital CRE, lowercase actor and ordinary hyphen. Repository names, package names and machine identifiers stay unchanged.

The segmented C surrounds a heated core. The orange hyphen pairs with that core. All lettering is vector geometry with no remote fonts.

| Surface | Asset |
| --- | --- |
| Light background | [Wordmark](wordmark-light.svg) · [PNG](wordmark-light.png) |
| Dark background | [Wordmark](wordmark-dark.svg) · [PNG](wordmark-dark.png) |
| Profile or launcher | [Full icon](icon.svg) · [192](icon-192.png) · [512](icon-512.png) |
| One ink | [Monochrome mark](mono.svg) |
| Browser tab | [Simplified SVG](favicon.svg) · [ICO](favicon.ico) · [16](favicon-16.png) · [32](favicon-32.png) · [48](favicon-48.png) |
| Home screen | [Apple 180](apple-touch-icon.png) · [Web manifest](site.webmanifest) |

Allow at least one core width around the mark. Below 48 px use the simplified favicon. Use the symbol on its own when a wordmark would be narrower than 220 px. Give a standalone image the accessible name “CRE-actor Foundry”. Use empty alt text next to an identical visible label.

On dark surfaces use ink #081625, ice #F0F7FC, turquoise #43E5DA and ember #FF893D. On white use ink, deep teal #00756F and burnt orange #D9500D.

## Web integration

Serve this directory at `./brand/` relative to the page or adjust the paths together. Keep the manifest beside its icons.

```html
<link rel="icon" href="./brand/favicon.ico" sizes="16x16 32x32 48x48">
<link rel="icon" href="./brand/favicon.svg" type="image/svg+xml" sizes="any">
<link rel="apple-touch-icon" href="./brand/apple-touch-icon.png">
<link rel="manifest" href="./brand/site.webmanifest">
<meta name="theme-color" content="#081625">
```
