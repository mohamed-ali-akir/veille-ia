// =============================================================
//  TESTS DU SITE (docs/app.js), sans navigateur
// -------------------------------------------------------------
//  app.js est chargé dans un « faux document » : juste assez pour
//  appeler ses fonctions et lire ce qu'elles fabriquent.
//  Pour les lancer :  node --test tests_site.mjs
// =============================================================

import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import vm from "node:vm";

/** Faux élément HTML : garde ses enfants et son texte. */
function fauxElement(balise = "div") {
    return {
        balise, enfants: [], textContent: "", hidden: false, dataset: {}, value: "",
        appendChild(enfant) { this.enfants.push(enfant); return enfant; },
        replaceChildren(...enfants) { this.enfants = enfants; },
        addEventListener() {}, setAttribute() {}, focus() {},
        querySelectorAll() { return []; },
    };
}

/** Charge docs/app.js dans un contexte isolé et renvoie ce contexte. */
function chargerApp() {
    const code = readFileSync(new URL("./docs/app.js", import.meta.url), "utf8");
    const contexte = {
        document: {
            getElementById: () => fauxElement(),
            createElement: balise => fauxElement(balise),
            createTextNode: texte => ({ balise: "#texte", textContent: texte }),
            addEventListener() {},
            querySelector: () => fauxElement(),
            activeElement: null,
        },
        // Pas de réseau : le chargement de articles.json échoue, app.js l'affiche et s'arrête
        fetch: () => Promise.reject(new Error("pas de réseau dans les tests")),
        location: { search: "", pathname: "/" },
        history: { replaceState() {} },
        window: { scrollTo() {} },
        URL, URLSearchParams, console,
    };
    vm.createContext(contexte);
    vm.runInContext(code, contexte);
    return contexte;
}

/** Surligne `mots` dans `texte` et renvoie les morceaux : [[balise, texte], ...]. */
function surligner(texte, mots) {
    const app = chargerApp();
    const element = fauxElement();
    app.ajouterTexteSurligne(element, texte, mots);
    return element.enfants.map(enfant => [enfant.balise, enfant.textContent]);
}

test("le mot cherché sans accent surligne le mot accentué", () => {
    assert.deepEqual(surligner("La sécurité des agents", ["securite"]),
        [["#texte", "La "], ["mark", "sécurité"], ["#texte", " des agents"]]);
});

test("un accent écrit en deux caractères (NFD) reste avec sa lettre", () => {
    // « e » suivi de l'accent aigu combinant (U+0301) : avant, le <mark> s'arrêtait après le « e »
    // et l'accent partait dans le morceau suivant, détaché de sa lettre.
    const texte = "Café IA";
    assert.deepEqual(surligner(texte, ["cafe"]),
        [["mark", "Café"], ["#texte", " IA"]]);
});

test("le compteur affiche les sources actives du fichier, pas celles vues dans les articles", () => {
    const app = chargerApp();
    // 3 noms dans les articles (dont une ancienne source Reddit), mais 2 sources actives
    const articles = [{ source: "A" }, { source: "B" }, { source: "Reddit r/LocalLLaMA" }];
    assert.equal(app.compterSources({ nombre_sources: 2, articles }), 2);
});

test("sans nombre_sources (ancien fichier), le compteur retombe sur les sources des articles", () => {
    const app = chargerApp();
    assert.equal(app.compterSources({ articles: [{ source: "A" }, { source: "A" }, { source: "B" }] }), 2);
});
