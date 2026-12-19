// SPDX-License-Identifier: MIT
import { appendFileSync } from 'node:fs';

const { PDF_SHA: digest, PDF_PAGES: pages, PDF_SKIPPED: skipped,
  PDF_EXPECTED: expected = '', PDF_DOWNLOAD: url = '', GITHUB_STEP_SUMMARY: summary } = process.env;

if (!/^[0-9a-f]{64}$/.test(digest) || !/^[1-9][0-9]*$/.test(pages) ||
    !/^[0-9]+$/.test(skipped) || (expected && !/^[0-9a-f]{64}$/i.test(expected))) {
  throw new Error('Missing or invalid PDF results.');
}
const changed = expected && expected.toLowerCase() !== digest;
const title = !expected ? 'PDF ready' : changed ? 'PDF changed' : 'PDF matches the reviewed file';
const lines = ['### ' + title, '', pages + (pages === '1' ? ' page' : ' pages')];
if (skipped !== '0') lines.push('', 'Markdown images printed as labels: ' + skipped);
if (url) {
  const link = new URL(url);
  if (link.protocol !== 'https:' || link.origin !== new URL(process.env.GITHUB_SERVER_URL).origin ||
      /[\s()<>]/.test(url)) throw new Error('Invalid artifact link.');
  lines.push('', '[Download the generated files](' + url + ')');
}
lines.push('', 'SHA-256  `' + digest + '`');
if (changed) {
  lines.push('', 'Expected  `' + expected + '`', '', 'Review the new PDF before updating the expected digest.');
  console.error('::error::The generated PDF differs from the reviewed SHA-256 digest.');
  process.exitCode = 1;
}
appendFileSync(summary, lines.join('\n') + '\n');
