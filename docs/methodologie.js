/* =============================================================
   PAGE MÉTHODOLOGIE : les chiffres et le tableau des sources
   =============================================================
   Remplit les chiffres et le tableau des sources à partir de articles.json.
   Ce script est dans un fichier à part, et non écrit dans la page : la
   Content-Security-Policy du site n'autorise que les scripts venus de
   fichiers du site, jamais un script écrit directement dans le HTML.
   ============================================================= */

fetch("articles.json", { cache: "no-cache" })
    .then(reponse => {
        // Une page d'erreur (404...) n'est pas du JSON : on s'arrête tout de suite
        if (!reponse.ok) throw new Error(`articles.json : erreur ${reponse.status}`);
        return reponse.json();
    })
    .then(donnees => {
        const stats = donnees.statistiques;
        document.getElementById("stat-collectes").textContent = stats.collectes;
        document.getElementById("stat-gardes").textContent = stats.gardes_mots_cles;
        document.getElementById("stat-analyses").textContent = stats.analyses_ia;
        document.getElementById("stat-affiches").textContent = stats.affiches;

        // Compte les articles affichés de chaque source
        const sources = {};
        for (const article of donnees.articles) {
            if (!sources[article.source]) {
                sources[article.source] = { categorie: article.categorie, nombre: 0 };
            }
            sources[article.source].nombre++;
        }

        const tableau = document.getElementById("tableau-sources");
        const noms = Object.keys(sources).sort((a, b) => sources[b].nombre - sources[a].nombre);
        for (const nom of noms) {
            const ligne = document.createElement("tr");
            for (const [texte, classe] of [[nom, ""], [sources[nom].categorie, ""], [sources[nom].nombre, "nombre"]]) {
                const cellule = document.createElement("td");
                cellule.textContent = texte;
                cellule.className = classe;
                ligne.appendChild(cellule);
            }
            tableau.appendChild(ligne);
        }
    })
    .catch(() => {
        // Fichier absent ou illisible : avant, l'erreur passait inaperçue et le tableau
        // restait vide sans explication. On le dit dans le tableau, comme le fait app.js.
        const ligne = document.createElement("tr");
        const cellule = document.createElement("td");
        cellule.colSpan = 3;
        cellule.textContent = "Impossible de charger les chiffres (fichier articles.json introuvable).";
        ligne.appendChild(cellule);
        document.getElementById("tableau-sources").replaceChildren(ligne);
    });
