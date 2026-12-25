"""Spanish and French sentences of the desktop windows."""

DESKTOP_TEXTS = {
    # Sentences of the desktop windows that hold a value.
    "Could not read template: {error}": (
        "No se pudo leer la plantilla: {error}",
        "Impossible de lire le modèle : {error}",
    ),
    "No movie selected.": ("Ninguna película seleccionada.", "Aucun film sélectionné."),
    "Wrote {count} file(s).": ("{count} archivo(s) escrito(s).", "{count} fichier(s) écrit(s)."),
    "Use {name} for the Extra?": (
        "¿Usar {name} para el extra?",
        "Utiliser {name} pour le supplément ?",
    ),
    "Option {name} = {value}": ("Opción {name} = {value}", "Option {name} = {value}"),
    "Parameter {name}: {description}": (
        "Parámetro {name}: {description}",
        "Paramètre {name} : {description}",
    ),
    "The existing file will be preserved as {name}.": (
        "El archivo existente se conservará como {name}.",
        "Le fichier existant sera gardé sous le nom {name}.",
    ),
    "Previous file: {name}": ("Archivo anterior: {name}", "Fichier précédent : {name}"),
    "Exported: {count}  ·  Left as they are: {rest}": (
        "Exportadas: {count}  ·  Sin cambios: {rest}",
        "Exportées : {count}  ·  Laissées telles quelles : {rest}",
    ),
    "Exported: {count}  ·  Left as they are: {rest}  ·  Skipped with a problem: {skipped}": (
        "Exportadas: {count}  ·  Sin cambios: {rest}  ·  Omitidas por un problema: {skipped}",
        "Exportées : {count}  ·  Laissées telles quelles : {rest}  ·  Ignorées à cause d’un "
        "problème : {skipped}",
    ),
    "Sorted the Extras of {count} movies.": (
        "Se ordenaron los extras de {count} película(s).",
        "Suppléments de {count} film(s) triés.",
    ),
    "Sorted the Extras of {count} movie.": (
        "Se ordenaron los extras de {count} película.",
        "Suppléments de {count} film triés.",
    ),
    "Sorted the Extras of {count} movies. Skipped with a problem: {skipped}.": (
        "Se ordenaron los extras de {count} película(s). Omitidas por un problema: {skipped}.",
        "Suppléments de {count} film(s) triés. Ignorés à cause d’un problème : {skipped}.",
    ),
    "Sorted the Extras of {count} movie. Skipped with a problem: {skipped}.": (
        "Se ordenaron los extras de {count} película. Omitidas por un problema: {skipped}.",
        "Suppléments de {count} film triés. Ignorés à cause d’un problème : {skipped}.",
    ),
    "Enter a picture size from 1 to {count} pixels, or leave it blank.": (
        "Escribe un tamaño de imagen de 1 a {count} píxeles, o déjalo vacío.",
        "Saisissez une taille d’image de 1 à {count} pixels, ou laissez vide.",
    ),
    "Choose 0 to {count} recent catalogs.": (
        "Elige de 0 a {count} catálogos recientes.",
        "Choisissez de 0 à {count} catalogues récents.",
    ),
    # Texts that windows get from another place.
    "Search in field": ("Buscar en el campo", "Chercher dans le champ"),
    "Search catalog": ("Buscar en el catálogo", "Chercher dans le catalogue"),
    "Movies. Enter edits, Space toggles checked, Control+A selects all results.": (
        "Películas. Intro edita, Espacio cambia la marca, Control+A selecciona todos los "
        "resultados.",
        "Films. Entrée modifie, Espace inverse la coche, Contrôle+A sélectionne tous les "
        "résultats.",
    ),
    "Poster results": ("Carteles de los resultados", "Affiches des résultats"),
    "Open GitHub Releases in your browser?": (
        "¿Abrir la página de versiones de GitHub en el navegador?",
        "Ouvrir la page des versions de GitHub dans le navigateur ?",
    ),
    "Download the installer from GitHub in your browser?": (
        "¿Descargar el instalador desde GitHub con el navegador?",
        "Télécharger le programme d’installation depuis GitHub dans le navigateur ?",
    ),
    "Open the GitHub release for downloads and installation instructions?": (
        "¿Abrir la versión en GitHub para ver las descargas y las instrucciones de instalación?",
        "Ouvrir la version sur GitHub pour les téléchargements et les instructions "
        "d’installation ?",
    ),
    "Choose a full-catalog template": (
        "Elige una plantilla para todo el catálogo",
        "Choisissez un modèle pour tout le catalogue",
    ),
    "Choose an individual-movie template": (
        "Elige una plantilla para cada película",
        "Choisissez un modèle pour chaque film",
    ),
    "Do not import": ("No importar", "Ne pas importer"),
    "Keep as extra value": (
        "Conservar como valor adicional",
        "Garder comme valeur supplémentaire",
    ),
    "Delete {name} from the borrowers?": (
        "¿Eliminar a {name} de los prestatarios?",
        "Supprimer {name} des emprunteurs ?",
    ),
    "Delete {name} from the borrowers and check in the {count} movies on loan?": (
        "¿Eliminar a {name} de los prestatarios y devolver {count} película(s) prestada(s)?",
        "Supprimer {name} des emprunteurs et enregistrer le retour de {count} film(s) prêté(s) ?",
    ),
    "Could not add borrower": (
        "No se pudo añadir el prestatario",
        "Impossible d’ajouter l’emprunteur",
    ),
    "Could not delete borrower": (
        "No se pudo eliminar el prestatario",
        "Impossible de supprimer l’emprunteur",
    ),
    "The picture file was not found.": (
        "No se encontró el archivo de imagen.",
        "Le fichier image est introuvable.",
    ),
    "Pictures outside the folders of this server: {count}.": (
        "Imágenes fuera de las carpetas de este servidor: {count}.",
        "Images hors des dossiers de ce serveur : {count}.",
    ),
    "Picture address": ("Dirección de la imagen", "Adresse de l’image"),
    "{shown} of {total} movies": ("{shown} de {total} películas", "{shown} films sur {total}"),
    "{shown} of {total} movies. Use Find to see the others.": (
        "{shown} de {total} películas. Usa Buscar para ver las demás.",
        "{shown} films sur {total}. Utilisez Rechercher pour voir les autres.",
    ),
    "{count} movies checked out to {name}.": (
        "Películas prestadas a {name}: {count}.",
        "Films prêtés à {name} : {count}.",
    ),
    "{count} movies checked in.": ("Películas devueltas: {count}.", "Films rendus : {count}."),
    "Check boxes": ("Casillas", "Cases à cocher"),
    "AMC Python Updates": ("Actualizaciones de AMC Python", "Mises à jour d’AMC Python"),
}
