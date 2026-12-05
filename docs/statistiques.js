/* =============================================================
   PAGE STATISTIQUES : articles par source et par catégorie
   =============================================================
   Les chiffres sont calculés au build par generer_site.py et lus
   dans articles.json (clé « repartition ») : cette page ne fait
   qu'afficher. Script dans un fichier à part à cause de la
   Content-Security-Policy (voir methodologie.js).
   ============================================================= */

/** Ajoute une ligne au tableau : `cellules` = liste de [texte ou élément, classe CSS]. */
function ajouterLigne(tableau, cellules) {
    const ligne = document.createElement("tr");
    for (const [contenu, classe] of cellules) {
        const cellule = document.createElement("td");
        cellule.className = classe;
        if (contenu instanceof Object) {
            cellule.appendChild(contenu);
        } else {
            cellule.textContent = contenu;  // textContent : jamais de HTML venu des données
        }
        ligne.appendChild(cellule);
    }
    tableau.appendChild(ligne);
}

/** Barre proportionnelle (élément <progress>, permis par la CSP contrairement à style="..."). */
function creerBarre(valeur, maximum) {
    const barre = document.createElement("progress");
    barre.max = Math.max(maximum, 1);
    barre.value = valeur;
    barre.setAttribute("aria-label", `${valeur} article(s)`);
    return barre;
}

function remplirTableau(idTableau, lignes, colonnes) {
    const tableau = document.getElementById(idTableau);
    const maximum = Math.max(0, ...lignes.map(ligne => ligne.nombre));
    for (const ligne of lignes) {
        const cellules = colonnes.map(cle => [ligne[cle], ""]);
        cellules.push([creerBarre(ligne.nombre, maximum), "barre-stat"]);
        cellules.push([String(ligne.nombre), "nombre"]);
        ajouterLigne(tableau, cellules);
    }
}

fetch("articles.json", { cache: "no-cache" })
    .then(reponse => {
        if (!reponse.ok) throw new Error(`articles.json : erreur ${reponse.status}`);
        return reponse.json();
    })
    .then(donnees => {
        const repartition = donnees.repartition;
        if (!repartition) throw new Error("articles.json sans répartition (ancien format)");

        // Total des sources actives seulement : les articles des sources retirées sont comptés à part
        const retirees = repartition.retirees || [];
        document.getElementById("stat-total").textContent = repartition.total_actives;
        document.getElementById("stat-sources").textContent = donnees.nombre_sources;
        document.getElementById("stat-maj").textContent = new Date(donnees.genere_le)
            .toLocaleString("fr-FR", { day: "numeric", month: "long", hour: "2-digit", minute: "2-digit" });

        remplirTableau("tableau-categories", repartition.par_categorie, ["nom"]);
        remplirTableau("tableau-sources", repartition.par_source, ["nom", "categorie"]);

        if (retirees.length > 0) {
            document.getElementById("stat-retirees").textContent = repartition.total_retirees;
            document.getElementById("stat-retirees-texte").hidden = false;
            document.getElementById("section-retirees").hidden = false;
            remplirTableau("tableau-retirees", retirees, ["nom", "categorie"]);
        }
    })
    .catch(() => {
        for (const [id, colonnes] of [["tableau-categories", 3], ["tableau-sources", 4]]) {
            const tableau = document.getElementById(id);
            const ligne = document.createElement("tr");
            const cellule = document.createElement("td");
            cellule.colSpan = colonnes;
            cellule.textContent = "Impossible de charger les statistiques (fichier articles.json introuvable ou trop ancien).";
            ligne.appendChild(cellule);
            tableau.replaceChildren(ligne);
        }
    });
