import {account,withinBudget} from '../../ledger.mjs';
import {readFileSync} from 'node:fs';
const {events,caps}=JSON.parse(readFileSync(0,'utf8'));
console.log(JSON.stringify({totals:account(events),within:withinBudget(events,caps)}));