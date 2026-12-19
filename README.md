# Print Markdown and HTML in GitHub Actions

Give reviewers a PDF of your README, release notes or HTML report. Fullbleed
adds a download link and page count to the job summary. It runs on the runner
with bundled fonts. Your project needs no build script or PDF service.

## Print your README

Save this as `.github/workflows/print.yml`. Commit the workflow to your
default branch and choose **Actions → Print README → Run workflow**.
It also runs on pull requests.

```yaml
name: Print README
on: [workflow_dispatch, pull_request]
permissions:
  contents: read
jobs:
  print:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1 # v7.0.1
        with:
          persist-credentials: false
      - uses: fullbleed-engine/pdf-action@v1.0.0
```

Open the run and download **document** under **Artifacts**. The ZIP contains
`document.pdf`. Anyone who can download the artifact can read it. Set
`artifact: ''` to keep the PDF in the job without uploading it.

## Compare two documents

<p>
  <a href="https://github.com/fullbleed-engine/pdf-action/releases/download/v1.0.0/guide.pdf"><img src="examples/guide.png" alt="Field notes with three walking routes, a table and an update checklist" width="46%"></a>
  <a href="https://github.com/fullbleed-engine/pdf-action/releases/download/v1.0.0/invoice.pdf"><img src="examples/invoice.png" alt="Northstar Studio invoice for three design services" width="46%"></a>
</p>

Open either PDF. For the [field guide](examples/notes.md), replace the
Fullbleed step with the following. Copy the example file into your project
or use your own path.

```yaml
      - uses: fullbleed-engine/pdf-action@v1.0.0
        with:
          source: examples/notes.md
          output: build/guide.pdf
          artifact: field-guide
          preview: true
          strict-images: true
```

The ZIP contains `guide.pdf` and `guide-pages/page-0001.png`.
Run `npx fullbleed@0.12.1 markdown examples/notes.md -o guide.pdf` with
Node.js 22 or newer to print the same example locally.

For the invoice, use the [HTML](examples/invoice.html) and
[print stylesheet](examples/invoice.css) together. A second page fails
this step. Give each PDF a different path and artifact name.

```yaml
      - uses: fullbleed-engine/pdf-action@v1.0.0
        id: invoice
        with:
          source: examples/invoice.html
          css: examples/invoice.css
          max-pages: 1
          output: build/invoice.pdf
          artifact: invoice
```

## Review changes

Open a PDF you trust. To check future renders, copy its 64-character SHA-256
from the job summary into `expected-sha256` under `with`. A different digest
fails the step **after** uploading the candidate when uploads are enabled.
A digest detects any change to the bytes, including a metadata change.
Review the file before accepting a new digest.

Read `${{ steps.invoice.outputs.pdf }}` in a later step for the relative file
path. The other outputs are `pages`, `sha256`, `skipped-images`, `previews`
(the PNG directory) and `artifact-url`. The last two are empty when disabled.

## Configure the step

| Input | Default | Supply |
| --- | --- | --- |
| `source` | `README.md` | UTF-8 `.md`, `.markdown`, `.htm` or `.html` |
| `output` | `document.pdf` | A new PDF path |
| `artifact` | `document` | A unique name, or `''` to skip upload |
| `preview` | `false` | `true` for 96 dpi PNGs in a new sibling `<stem>-pages` directory |
| `paper` | `A4` | `A4` or `Letter`. A CSS `@page` rule can override it. |
| `theme` | `field` | Markdown only. Choose `field`, `studio` or `ink`. |
| `css` | empty | Stylesheet path |
| `font` | empty | TTF or OTF body font path |
| `images` | empty | PNG or JPEG paths, one per line, relative to the source folder |
| `strict-images` | `false` | For Markdown, fail on images printed as labels |
| `max-pages` | `100` | Integer 1 to 1000 |
| `expected-sha256` | empty | Reviewed PDF digest |

Paths start at the workspace root except for images. Use forward slashes.
The action rejects symlinks, hidden paths, parent traversal and glob patterns.
For `docs/guide.md` with `![Map](figures/map.png)`, commit `docs/figures/map.png`
and set `images: figures/map.png`. In HTML use `src="assets/figures/map.png"`
with the same input.

Markdown prints raw HTML as text, links as labels and unattached pictures as
text. Use static HTML for authored markup. Rendering does not run scripts
or fetch URLs. Keep the converted HTML and CSS within 4,000,000 bytes combined
and the attached files within 64 MiB. Rendering has a 90-second timeout.

## How it runs

The composite action uses Node.js 24 and installs [locked packages](package-lock.json)
with lifecycle scripts disabled in a temporary folder. Setup needs network access.
[Fullbleed 0.12.1](https://www.npmjs.com/package/fullbleed/v/0.12.1)
renders in a separate process. Use GitHub-hosted runners and grant only the
permissions the job needs. Pin a reviewed commit for an immutable workflow.

[Tests](.github/workflows/test.yml) · [Try Markdown in your browser](https://fullbleed-engine.github.io/fullbleed-node/) · [CSS coverage](https://docs.fullbleed.dev/css-coverage/) · [Engine source](https://github.com/fullbleed-engine/fullbleed-official) · [MIT license](LICENSE)
