const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const source = fs.readFileSync(path.join(__dirname, '../Laboratorio 2/app.js'), 'utf8');
const code = source
    .replace('https://TU-FUNCTION-URL-WRITER/', 'https://writer.example.invalid/')
    .replace('https://TU-FUNCTION-URL-READER/', 'https://reader.example.invalid/');

class Element {
    constructor() {
        this.handlers = {};
        this.children = [];
        this.fields = new Map();
        this.classList = { add() {}, remove() {} };
        this.style = {};
    }

    addEventListener(event, callback) { this.handlers[event] = callback; }
    appendChild(child) { this.children.push(child); }
    querySelector(selector) {
        if (!this.fields.has(selector)) this.fields.set(selector, new Element());
        return this.fields.get(selector);
    }
    reset() {}
    focus() {}
}

async function main() {
    const nodes = new Element();
    const el = key => nodes.querySelector(key);
    el('nombre').value = 'Nombre ficticio';
    el('calificacion').value = '0';
    el('nota').value = 'Observación ficticia';
    el('limitSelect').value = '2';
    const calls = [];
    let readFails = true;
    const fakeFetch = async (value, { method = 'GET', body } = {}) => {
        const url = new URL(value);
        calls.push({ method, url, body });
        if (method === 'POST') {
            assert.equal(url.host, 'writer.example.invalid');
            assert.equal(JSON.parse(body).grade, 0);
            return new Response(JSON.stringify({ status: 'ok', id: 'TEST-123' }), { status: 201 });
        }
        assert.equal(url.host, 'reader.example.invalid');
        assert.equal(url.searchParams.get('limit'), '2');
        return new Response(JSON.stringify({ count: 2, items: [
            { id: 'TEST-123', name: 'Ficticio', note: 'Observación ficticia', grade: 0, created_at: 20 },
            { id: 'TEST-456', name: 'Anterior', note: 'Nota antigua', created_at: 10 },
        ] }), { status: readFails ? 500 : 200 });
    };
    vm.runInNewContext(code, {
        document: { getElementById: el, createElement: () => new Element() },
        window: { addEventListener() {} }, console: new Proxy({}, { get: () => () => {} }),
        fetch: fakeFetch, URL, performance, setTimeout: () => 1, clearTimeout() {},
    });
    await el('notaForm').handlers.submit({ preventDefault() {} });
    assert.deepEqual(calls.map(x => x.method), ['POST', 'GET']);
    assert.equal(el('submitBtn').disabled, false);
    assert.match(el('message').textContent, /Nota guardada · ID: TEST-123.*Pulsa Actualizar/);
    readFails = false;
    await el('refreshBtn').handlers.click();
    assert.deepEqual(calls.map(x => x.method), ['POST', 'GET', 'GET']);
    assert.equal(el('refreshBtn').disabled, false);
    const cards = el('notasList').children;
    assert.equal(cards[0].querySelector('.nota-grade span').textContent, '0.0');
    assert.equal(cards[1].querySelector('.nota-grade span').textContent, 'Sin calificar');
    assert.equal(cards[0].querySelector('.nota-text').textContent, 'Observación ficticia');
    console.log('Frontend OK: sin Lucide; POST correcto, GET fallido y recuperación sin reenvío.');
}

main().catch(error => { console.error(error); process.exitCode = 1; });
