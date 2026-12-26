// node build.mjs [--dev]  ->  dist/, ready to publish
import { build } from 'esbuild'; import fs from 'node:fs'; import crypto from 'node:crypto';
const dev = process.argv.includes('--dev');
fs.cpSync('public', 'dist', { recursive: true });
await build({ entryPoints: ['src/main.js'], bundle: true, minify: !dev, format: 'esm', target: 'es2021', outfile: 'dist/app.js', define: { DEBUG: String(dev) }, legalComments: 'none' });
await build({ entryPoints: ['style.css'], minify: !dev, outfile: 'dist/style.css', external: ['*.woff2'], bundle: true });
const tag = f => crypto.createHash('sha1').update(fs.readFileSync('dist/' + f)).digest('hex').slice(0, 8);
fs.writeFileSync('dist/index.html', fs.readFileSync('index.html', 'utf8').replace('src="app.js"', `src="app.js?v=${tag('app.js')}"`).replace('href="style.css"', `href="style.css?v=${tag('style.css')}"`));
fs.writeFileSync('dist/.nojekyll', ''); console.log('built', (fs.statSync('dist/app.js').size / 1024 | 0) + ' KB of script');
