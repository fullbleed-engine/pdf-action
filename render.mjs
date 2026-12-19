// SPDX-License-Identifier: MIT
import { createHash } from 'node:crypto';
import { appendFileSync, lstatSync, mkdirSync, readFileSync, realpathSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { join, resolve } from 'node:path';

// Resolve from the temporary project populated by npm ci, even when the action
// is invoked locally inside another Node project.
const require = createRequire(resolve('package.json'));
const { renderPdf, FullbleedError } = require('fullbleed');
const workspace = realpathSync(process.env.GITHUB_WORKSPACE);
const input = name => process.env['PDF_' + name] || '';
class InputError extends Error {}

function flag(name) {
  const value = input(name);
  if (value !== 'true' && value !== 'false') throw new InputError('Use true or false for Boolean inputs.');
  return value === 'true';
}

// The returned PDF path is also an upload-artifact pattern and a workflow
// output. Reject globs, control characters, drive prefixes and hidden paths.
function relative(name, extension) {
  const path = name.replace(/^\.\//, '');
  if (!extension.test(path) || path.split('/').some(part =>
    !/^[\p{L}\p{N}_-][\p{L}\p{M}\p{N} _.-]*$/u.test(part) || /[. ]$/.test(part)
    || /^(con|prn|aux|nul|com[0-9]|lpt[0-9])(\.|$)/i.test(part))) {
    throw new InputError('Check the path and file extension. Use relative paths with forward slashes.');
  }
  return path;
}

function file(name, create = false) {
  const parts = name.split('/');
  const leaf = parts.pop();
  let dir = workspace;
  for (const part of parts) {
    dir = join(dir, part);
    let info = lstatSync(dir, { throwIfNoEntry: false });
    if (!info && create) {
      mkdirSync(dir);
      info = lstatSync(dir);
    }
    if (!info?.isDirectory()) throw new InputError('Missing folder or symlink in a file path.');
  }
  return join(dir, leaf);
}

function read(name, limit) {
  const path = file(name);
  const info = lstatSync(path, { throwIfNoEntry: false });
  if (!info?.isFile()) throw new InputError('Expected a regular file in the workspace.');
  if (info.size > limit) throw new InputError('Source or asset byte limit exceeded.');
  return readFileSync(path);
}

const text = name => new TextDecoder('utf-8', { fatal: true }).decode(read(name, 4_000_000));

async function main() {
  const source = relative(input('SOURCE'), /\.(md|markdown|html?)$/i);
  const output = relative(input('OUTPUT'), /\.pdf$/i);
  const markdown = /\.(md|markdown)$/i.test(source);
  const paper = input('PAPER');
  const theme = input('THEME');
  const maxPages = Number(input('MAX_PAGES'));
  const preview = flag('PREVIEW');
  const strict = flag('STRICT_IMAGES');
  if (input('EXPECTED') && !/^[0-9a-f]{64}$/i.test(input('EXPECTED'))) {
    throw new InputError('expected-sha256 must be a 64-digit hexadecimal PDF digest.');
  }
  if (strict && !markdown) throw new InputError('strict-images applies to Markdown only.');
  if (!['A4', 'Letter'].includes(paper)) throw new InputError('Choose A4 or Letter.');
  if (!['field', 'studio', 'ink'].includes(theme)) throw new InputError('Choose field, studio or ink.');
  if (!/^[1-9][0-9]*$/.test(input('MAX_PAGES')) || !Number.isInteger(maxPages) || maxPages < 1 || maxPages > 1000) {
    throw new InputError('max-pages must be an integer from 1 to 1000.');
  }
  const content = text(source);
  const custom = input('CSS') ? text(relative(input('CSS'), /\.css$/i)) : '';
  const folder = source.slice(0, source.lastIndexOf('/') + 1);
  const images = Object.create(null);
  let remaining = 64 * 1024 * 1024;
  for (const path of input('IMAGES').split(/\r?\n/).map(s => s.trim()).filter(Boolean)) {
    const name = relative(path, /\.(png|jpe?g)$/i);
    if (Object.hasOwn(images, name)) throw new InputError('Duplicate image attachment.');
    images[name] = read(folder + name, remaining);
    remaining -= images[name].length;
  }
  const fontPath = input('FONT') ? relative(input('FONT'), /\.(ttf|otf)$/i) : '';
  const face = /\.otf$/i.test(fontPath) ? 'body.otf' : 'body.ttf';
  const font = fontPath ? { name: face, data: read(fontPath, remaining) } : undefined;

  let document, skipped = 0;
  if (markdown) {
    const { prepareMarkdown } = require('fullbleed/markdown');
    const prepared = prepareMarkdown(content, { paper, theme, css: custom, images, font });
    document = prepared.document;
    skipped = prepared.skippedImages;
    if (skipped && strict) {
      throw new InputError('Markdown images would print as labels. Attach them with images or fix the paths.');
    }
  } else {
    const css = '@page { size: ' + paper + '; }\n'
      + (font ? '@font-face { font-family: LocalBody; src: url("assets/' + face + '") }\nbody { font-family: LocalBody }\n' : '')
      + custom;
    document = { html: content, css, fonts: font ? [font] : [], assets: images };
  }
  const result = await renderPdf({
    ...document, maxPages, previewDpi: preview ? 96 : 0,
    isolation: 'process', timeoutMs: 90_000,
  });

  const pdfPath = file(output, true);
  const previews = preview ? output.slice(0, -4) + '-pages' : '';
  const saved = [output];
  if (lstatSync(pdfPath, { throwIfNoEntry: false })) {
    throw new InputError('Refusing to overwrite the PDF. Choose a new output path.');
  }
  if (preview) {
    // The preview directory must be new. Upload only named pages, never a glob.
    mkdirSync(file(previews));
    for (const [i, bytes] of result.previews.entries()) {
      const name = previews + '/page-' + String(i + 1).padStart(4, '0') + '.png';
      writeFileSync(file(name), bytes, { flag: 'wx' });
      saved.push(name);
    }
  }
  writeFileSync(pdfPath, result.pdf, { flag: 'wx' });
  const sha256 = createHash('sha256').update(result.pdf).digest('hex');
  appendFileSync(process.env.GITHUB_OUTPUT, [
    'pdf=' + output, 'pages=' + result.pages, 'sha256=' + sha256,
    'skipped-images=' + skipped, 'previews=' + previews,
    'files<<END_PDF_FILES', ...saved, 'END_PDF_FILES', '',
  ].join('\n'));
  console.log('Rendered', result.pages, 'page(s) with Fullbleed', result.engineVersion, 'SHA-256', sha256);
  if (skipped) console.warn('::warning::Markdown images printed as labels (remote or missing attachment): ' + skipped);
}

main().catch(error => {
  // Keep document data, file names and renderer output out of the command stream.
  if (error instanceof InputError) console.error(error.message);
  else if (error instanceof FullbleedError) console.error('Fullbleed render failed:', error.code);
  else if (error.code === 'EEXIST') console.error('Choose a new path. The PDF or preview directory already exists.');
  else console.error('Could not read UTF-8 input or save the PDF.');
  process.exitCode = 1;
});
