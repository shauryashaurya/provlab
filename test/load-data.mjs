// Loads the catalog and tutorials from data/ for the Node tests
import fs from 'fs';
import { configure } from '../src/lib/sources.js';
import { hydrate } from '../src/lib/tutorials.js';

const json = p => JSON.parse(fs.readFileSync('data/' + p, 'utf8'));
export const catalog = json('catalog.json');
configure(catalog.sources);
export const LEVELS = json('atlas.json').levels;
export const TIERS = Object.fromEntries(catalog.tutorials.map(t => [t.id, hydrate(json(t.file))]));
export const DATASET = Object.values(TIERS).filter(t => t.engine === 'sparql');
