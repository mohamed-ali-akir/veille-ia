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

/** Exécute docs/statistiques.js avec un faux articles.json et renvoie les tableaux remplis. */
async function chargerStatistiques(donnees) {
    const elements = {};
    const contexte = {
        document: {
            getElementById: id => (elements[id] ??= fauxElement()),
            createElement: balise => fauxElement(balise),
        },
        fetch: () => Promise.resolve({ ok: true, json: () => Promise.resolve(donnees) }),
        Math, Object, Date,
    };
    vm.createContext(contexte);
    vm.runInContext(readFileSync(new URL("./docs/statistiques.js", import.meta.url), "utf8"), contexte);
    await new Promise(resolve => setTimeout(resolve, 20));  // laisse finir les promesses de fetch
    return elements;
}

const textesDeLigne = ligne => ligne.enfants.map(cellule => cellule.textContent);

test("la page statistiques affiche une ligne par source et par catégorie", async () => {
    const elements = await chargerStatistiques({
        genere_le: "2026-12-01T10:00:00+00:00", nombre_sources: 2, articles: [{}, {}, {}, {}, {}],
        repartition: {
            par_source: [{ nom: "A", categorie: "Blogs", nombre: 3 }, { nom: "B", categorie: "Blogs", nombre: 0 }],
            par_categorie: [{ nom: "Blogs", nombre: 3 }],
            retirees: [{ nom: "Reddit ancien", categorie: "Communauté", nombre: 2 }],
            total_actives: 3, total_retirees: 2,
        },
    });
    // Le total annoncé est celui des sources actives (3), pas celui de tous les articles (5)
    assert.equal(elements["stat-total"].textContent, 3);
    assert.equal(elements["stat-retirees"].textContent, 2);
    assert.equal(elements["section-retirees"].hidden, false);
    const retirees = elements["tableau-retirees"].enfants;
    assert.equal(retirees.length, 1);
    assert.deepEqual([textesDeLigne(retirees[0])[0], textesDeLigne(retirees[0])[3]], ["Reddit ancien", "2"]);
    assert.equal(elements["stat-sources"].textContent, 2);
    const sources = elements["tableau-sources"].enfants;
    assert.equal(sources.length, 2);
    assert.deepEqual([textesDeLigne(sources[0])[0], textesDeLigne(sources[0])[1], textesDeLigne(sources[0])[3]], ["A", "Blogs", "3"]);
    assert.equal(sources[0].enfants[2].enfants[0].value, 3);   // barre pleine
    assert.equal(sources[1].enfants[2].enfants[0].value, 0);
    assert.equal(elements["tableau-categories"].enfants.length, 1);
});

test("sans source retirée, la section reste cachée", async () => {
    const elements = await chargerStatistiques({
        genere_le: "2026-12-01T10:00:00+00:00", nombre_sources: 1, articles: [{}],
        repartition: { par_source: [{ nom: "A", categorie: "X", nombre: 1 }], par_categorie: [{ nom: "X", nombre: 1 }],
                       retirees: [], total_actives: 1, total_retirees: 0 },
    });
    // La section (cachée dans le HTML) n'est pas touchée : elle reste cachée
    assert.equal(elements["section-retirees"], undefined);
    assert.equal(elements["tableau-retirees"], undefined);
    assert.equal(elements["stat-total"].textContent, 1);
});

test("un nom de source piégé reste du texte (jamais du HTML)", async () => {
    const piege = '<img src=x onerror="alert(1)">';
    const elements = await chargerStatistiques({
        genere_le: "2026-12-01T10:00:00+00:00", nombre_sources: 1, articles: [{}],
        repartition: { par_source: [{ nom: piege, categorie: "X", nombre: 1 }], par_categorie: [{ nom: "X", nombre: 1 }] },
    });
    assert.equal(elements["tableau-sources"].enfants[0].enfants[0].textContent, piege);
});

test("un articles.json sans répartition affiche un message au lieu d'un tableau vide", async () => {
    const elements = await chargerStatistiques({ genere_le: "2026-12-01T10:00:00+00:00", articles: [] });
    assert.match(elements["tableau-sources"].enfants[0].enfants[0].textContent, /Impossible de charger/);
});

// ---------- Article piégé (OWASP LLM05 : sortie de l'IA affichée sans risque) ----------

/** Tous les éléments d'un arbre de faux éléments (l'élément lui-même compris). */
function tousLesElements(element) {
    return [element, ...(element.enfants ?? []).flatMap(tousLesElements)];
}

test("un article piégé (titre, résumé, lien) s'affiche comme du texte, sans lien dangereux", () => {
    const app = chargerApp();
    const piege = '<img src=x onerror="alert(1)">';
    const carte = app.creerCarte({
        titre: `Titre ${piege}`, url: "javascript:alert(1)", source: "Test",
        resume: `Résumé ${piege} [Clique](https://pirate.test)`, justification: `<b>5/5</b> ${piege}`,
        note: 5, tags: ["LLM"], date: "2026-12-01T10:00:00+00:00", collecte: "2026-12-01T10:00:00+00:00",
    }, ["titre"]);
    const elements = tousLesElements(carte);
    // Seules les balises prévues par app.js : aucune balise venue des données
    const balisesPrevues = new Set(["article", "div", "span", "h3", "a", "mark", "#texte", "p",
        "details", "summary", "button"]);
    for (const element of elements) assert.ok(balisesPrevues.has(element.balise), element.balise);
    // Le lien "javascript:" n'est jamais rendu cliquable
    const liens = elements.filter(element => element.balise === "a");
    assert.equal(liens.length, 1);
    assert.equal(liens[0].href, undefined);
    // Le texte piégé est bien là, tel quel, comme du texte
    const texte = elements.map(element => element.textContent).join("");
    assert.ok(texte.includes(piege));
    assert.ok(texte.includes("<b>5/5</b>"));
});

test("le JavaScript du site n'insère jamais de HTML (innerHTML, outerHTML, document.write...)", () => {
    for (const fichier of ["app.js", "methodologie.js", "statistiques.js"]) {
        const code = readFileSync(new URL(`./docs/${fichier}`, import.meta.url), "utf8");
        assert.doesNotMatch(code, /innerHTML|outerHTML|insertAdjacentHTML|document\.write|eval\(|new Function/, fichier);
    }
});
