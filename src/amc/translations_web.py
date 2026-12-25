"""Spanish and French texts of the web pages that everyone can see."""

WEB_TEXTS = {
    # Sign-in and the catalog page.
    "Account secret": ("Clave de la cuenta", "Clé du compte"),
    "Sign in": ("Iniciar sesión", "Se connecter"),
    "Sign in to edit": ("Iniciar sesión para editar", "Se connecter pour modifier"),
    "Sign out": ("Cerrar sesión", "Se déconnecter"),
    "Sign out all browsers": (
        "Cerrar sesión en todos los navegadores",
        "Déconnecter tous les navigateurs",
    ),
    "Try again": ("Intentar de nuevo", "Réessayer"),
    "Incorrect editor secret.": ("La clave no es correcta.", "La clé est incorrecte."),
    "Too many attempts with a wrong secret. Wait a moment.": (
        "Demasiados intentos con una clave incorrecta. Espera un momento.",
        "Trop de tentatives avec une clé incorrecte. Patientez un instant.",
    ),
    "{title} — AMC Python": ("{title} — AMC Python", "{title} — AMC Python"),
    "Skip to results": ("Ir a los resultados", "Aller aux résultats"),
    "Catalog menu": ("Menú del catálogo", "Menu du catalogue"),
    "Catalog views": ("Vistas del catálogo", "Vues du catalogue"),
    "Catalog pages": ("Páginas del catálogo", "Pages du catalogue"),
    "Catalog page": ("Página del catálogo", "Page du catalogue"),
    "Movie catalog": ("Catálogo de películas", "Catalogue de films"),
    "Movie posters": ("Carteles de las películas", "Affiches des films"),
    "Scrollable movie table": ("Tabla de películas desplazable", "Tableau de films défilant"),
    "Phone QR": ("QR para el móvil", "QR pour le téléphone"),
    "Print reports": ("Imprimir informes", "Imprimer des rapports"),
    "Manage catalog": ("Gestionar el catálogo", "Gérer le catalogue"),
    "Apply filters": ("Aplicar filtros", "Appliquer les filtres"),
    "Search in": ("Buscar en", "Chercher dans"),
    "Exclude matches": ("Excluir coincidencias", "Exclure les résultats"),
    "Rows": ("Filas", "Lignes"),
    "Descending (level {number})": (
        "Descendente (nivel {number})",
        "Décroissant (niveau {number})",
    ),
    "Field names and operators": (
        "Nombres de campos y operadores",
        "Noms de champs et opérateurs",
    ),
    "Fields": ("Campos", "Champs"),
    "Operators": ("Operadores", "Opérateurs"),
    "Table columns": ("Columnas de la tabla", "Colonnes du tableau"),
    "More columns": ("Más columnas", "Plus de colonnes"),
    "Order": ("Orden", "Ordre"),
    "Widths in pixels": ("Anchos en píxeles", "Largeurs en pixels"),
    "Widths in pixels, such as title:300,year:80": (
        "Anchos en píxeles, como title:300,year:80",
        "Largeurs en pixels, par exemple title:300,year:80",
    ),
    "Go to movie": ("Ir a la película", "Aller au film"),
    "Movie {number} is outside these results.": (
        "La película {number} no está en estos resultados.",
        "Le film {number} n’est pas dans ces résultats.",
    ),
    "Showing {first}–{last} of {found} matching movie(s); {count} total": (
        "Se muestran {first}–{last} de {found} película(s) encontrada(s); {count} en total",
        "{first}–{last} sur {found} film(s) trouvé(s) ; {count} au total",
    ),
    "Showing rows {first}–{last} of {rows}, {found} matching movie(s); {count} total": (
        "Se muestran las filas {first}–{last} de {rows}, {found} película(s) encontrada(s); "
        "{count} en total",
        "Lignes {first}–{last} sur {rows}, {found} film(s) trouvé(s) ; {count} au total",
    ),
    "Showing groups {first}–{last} of {groups}, {found} matching movie(s); {count} total": (
        "Se muestran los grupos {first}–{last} de {groups}, {found} película(s) encontrada(s); "
        "{count} en total",
        "Groupes {first}–{last} sur {groups}, {found} film(s) trouvé(s) ; {count} au total",
    ),
    "No movies match these filters. Change the search or clear filters to see all movies.": (
        "Ninguna película coincide con estos filtros. Cambia la búsqueda o borra los filtros "
        "para ver todas las películas.",
        "Aucun film ne correspond à ces filtres. Modifiez la recherche ou effacez les filtres "
        "pour voir tous les films.",
    ),
    "This catalog has no movies yet.": (
        "Este catálogo aún no tiene películas.",
        "Ce catalogue ne contient pas encore de films.",
    ),
    "All groups ({count})": ("Todos los grupos ({count})", "Tous les groupes ({count})"),
    "Actions": ("Acciones", "Actions"),
    "Actions for {title}": ("Acciones para {title}", "Actions pour {title}"),
    "for {title}": ("para {title}", "pour {title}"),
    "Edit {title}": ("Editar {title}", "Modifier {title}"),
    "Select {title}": ("Seleccionar {title}", "Sélectionner {title}"),
    "Loaned to {name}": ("Prestada a {name}", "Prêté à {name}"),
    "Open full details": ("Abrir la ficha completa", "Ouvrir la fiche complète"),
    "Full details": ("Ficha completa", "Fiche complète"),
    "HTML movie card": ("Ficha HTML", "Fiche HTML"),
    "Posters": ("Carteles", "Affiches"),
    "About": ("Acerca de", "À propos"),
    "The pictures of {count} movie(s) are not shown here, because they are outside the catalog "
    "folder. The person who runs the server can allow their folder with --picture-folder FOLDER.": (
        "Las imágenes de {count} película(s) no se muestran aquí porque están fuera de la "
        "carpeta del catálogo. Quien administra el servidor puede permitir su carpeta con "
        "--picture-folder CARPETA.",
        "Les images de {count} film(s) ne sont pas affichées ici, car elles sont hors du dossier "
        "du catalogue. La personne qui gère le serveur peut autoriser leur dossier avec "
        "--picture-folder DOSSIER.",
    ),
    "The picture is outside the catalog folder. The person who runs the server can allow its "
    "folder with --picture-folder FOLDER.": (
        "La imagen está fuera de la carpeta del catálogo. Quien administra el servidor puede "
        "permitir su carpeta con --picture-folder CARPETA.",
        "L’image est hors du dossier du catalogue. La personne qui gère le serveur peut "
        "autoriser son dossier avec --picture-folder DOSSIER.",
    ),
    "Catalog reload failed; showing the last valid snapshot: {error}": (
        "No se pudo volver a cargar el catálogo; se muestra la última versión válida: {error}",
        "Le catalogue n’a pas pu être rechargé ; voici la dernière version valide : {error}",
    ),
    "The person who runs the server can look at the file.": (
        "Quien administra el servidor puede revisar el archivo.",
        "La personne qui gère le serveur peut vérifier le fichier.",
    ),
    # Selected movies.
    "Batch actions": ("Acciones con varias películas", "Actions groupées"),
    "{count} selected": ("{count} seleccionada(s)", "{count} sélectionné(s)"),
    "{count} selected (limit {limit})": (
        "{count} seleccionada(s) (máximo {limit})",
        "{count} sélectionné(s) (maximum {limit})",
    ),
    "Select page": ("Seleccionar la página", "Sélectionner la page"),
    "Invert page": ("Invertir la página", "Inverser la page"),
    "Select all {count} matches": (
        "Seleccionar las {count} coincidencias",
        "Sélectionner les {count} résultats",
    ),
    "Duplicate selection": ("Duplicar la selección", "Dupliquer la sélection"),
    "Check out selection": ("Prestar la selección", "Prêter la sélection"),
    "Export selection": ("Exportar la selección", "Exporter la sélection"),
    "Print selection": ("Imprimir la selección", "Imprimer la sélection"),
    "Edit selection": ("Editar la selección", "Modifier la sélection"),
    "Replacement": ("Valor nuevo", "Nouvelle valeur"),
    "Apply to selected movies": (
        "Aplicar a las películas seleccionadas",
        "Appliquer aux films sélectionnés",
    ),
    "Run script on selection": (
        "Ejecutar un guion con la selección",
        "Exécuter un script sur la sélection",
    ),
    "Run script on shown movies": (
        "Ejecutar un guion con las películas mostradas",
        "Exécuter un script sur les films affichés",
    ),
    "(up to {count})": ("(hasta {count})", "({count} au maximum)"),
    "Select up to {count} movies at once.": (
        "Selecciona hasta {count} películas a la vez.",
        "Sélectionnez au plus {count} films à la fois.",
    ),
    "Apply this change to {count} selected movies?": (
        "¿Aplicar este cambio a las {count} películas seleccionadas?",
        "Appliquer cette modification aux {count} films sélectionnés ?",
    ),
    "Drop a picture file.": ("Suelta un archivo de imagen.", "Déposez un fichier image."),
    "Do not ask again": ("No volver a preguntar", "Ne plus demander"),
    # One movie.
    "Poster for {title}": ("Cartel de {title}", "Affiche de {title}"),
    "Picture for {title}": ("Imagen de {title}", "Image de {title}"),
    "Picture: {name}": ("Imagen: {name}", "Image : {name}"),
    "Extra {number}": ("Extra {number}", "Supplément {number}"),
    "Open movie URL": ("Abrir la dirección de la película", "Ouvrir l’adresse du film"),
    "Could not save changes": (
        "No se pudieron guardar los cambios",
        "Impossible d’enregistrer les modifications",
    ),
    "Use your browser’s Back button to return to the form.": (
        "Usa el botón Atrás del navegador para volver al formulario.",
        "Utilisez le bouton Retour du navigateur pour revenir au formulaire.",
    ),
    "IMDb update": ("Actualización de IMDb", "Mise à jour IMDb"),
    "No field changes were found.": (
        "No se encontraron cambios en los campos.",
        "Aucune modification de champ trouvée.",
    ),
    "Selected picture preview": ("Vista previa de la imagen elegida", "Aperçu de l’image choisie"),
    # Extras.
    "Back to movie editor": ("Volver al editor de la película", "Retour à l’éditeur du film"),
    "Back to catalog": ("Volver al catálogo", "Retour au catalogue"),
    "All Extras": ("Todos los extras", "Tous les suppléments"),
    "Selected Extras": ("Extras seleccionados", "Suppléments sélectionnés"),
    "Select Extras": ("Seleccionar extras", "Sélectionner des suppléments"),
    "Select a whole group": ("Seleccionar un grupo entero", "Sélectionner un groupe entier"),
    "Whole group": ("Grupo entero", "Groupe entier"),
    "Select": ("Seleccionar", "Sélectionner"),
    "Open {title}": ("Abrir {title}", "Ouvrir {title}"),
    "Untitled extra": ("Extra sin título", "Supplément sans titre"),
    "No extras.": ("No hay extras.", "Aucun supplément."),
    "New value": ("Valor nuevo", "Nouvelle valeur"),
    "Change field": ("Cambiar el campo", "Modifier le champ"),
    "Copy to movie": ("Copiar a la película", "Copier dans le film"),
    "Remove selected": ("Quitar los seleccionados", "Supprimer la sélection"),
    "Sort all Extras": ("Ordenar todos los extras", "Trier tous les suppléments"),
    "Save extra": ("Guardar extra", "Enregistrer le supplément"),
    "Remove extra": ("Quitar extra", "Supprimer le supplément"),
    "Create Extras": ("Crear extras", "Créer des suppléments"),
    "Create Extras from pictures": (
        "Crear extras a partir de imágenes",
        "Créer des suppléments à partir d’images",
    ),
    "Picture files": ("Archivos de imagen", "Fichiers image"),
    "Each picture becomes an Extra with the name of its file.": (
        "Cada imagen se convierte en un extra con el nombre de su archivo.",
        "Chaque image devient un supplément portant le nom de son fichier.",
    ),
    "Next Extra": ("Extra siguiente", "Supplément suivant"),
    "Previous Extra": ("Extra anterior", "Supplément précédent"),
    "{title} · {number} of {count}": (
        "{title} · {number} de {count}",
        "{title} · {number} sur {count}",
    ),
    "Save picture as a file": (
        "Guardar la imagen como archivo",
        "Enregistrer l’image dans un fichier",
    ),
    "Remove picture": ("Quitar la imagen", "Retirer l’image"),
    "No picture.": ("Sin imagen.", "Pas d’image."),
    "The picture cannot be shown here. Check its path.": (
        "La imagen no se puede mostrar aquí. Comprueba su ruta.",
        "L’image ne peut pas être affichée ici. Vérifiez son chemin.",
    ),
    "Sort the Extras inside each movie. Movies keep their places. You can undo this on the "
    "Manage catalog page.": (
        "Ordena los extras dentro de cada película. Las películas conservan su lugar. Puedes "
        "deshacerlo en la página Gestionar el catálogo.",
        "Trie les suppléments de chaque film. Les films gardent leur place. Vous pouvez annuler "
        "cette action sur la page Gérer le catalogue.",
    ),
    "Cast": ("Reparto", "Distribution"),
    # Loans.
    "On loan to {name}": ("Prestadas a {name}", "Prêtés à {name}"),
    "Return": ("Devolver", "Retour"),
    "Check in selected movies": (
        "Devolver las películas seleccionadas",
        "Enregistrer le retour des films sélectionnés",
    ),
    "Check out movies": ("Prestar películas", "Prêter des films"),
    "Add a borrower": ("Añadir un prestatario", "Ajouter un emprunteur"),
    "Add borrower": ("Añadir prestatario", "Ajouter l’emprunteur"),
    "Delete {name}": ("Eliminar {name}", "Supprimer {name}"),
    "Delete this borrower": ("Eliminar este prestatario", "Supprimer cet emprunteur"),
    "Delete this borrower and check in {count} movies": (
        "Eliminar este prestatario y devolver {count} película(s)",
        "Supprimer cet emprunteur et enregistrer le retour de {count} film(s)",
    ),
    "No movies are on loan.": ("No hay películas prestadas.", "Aucun film n’est prêté."),
    "The first {shown} of {count} loans. Choose a borrower to see less.": (
        "Los primeros {shown} de {count} préstamos. Elige un prestatario para ver menos.",
        "Les {shown} premiers prêts sur {count}. Choisissez un emprunteur pour en voir moins.",
    ),
    "Movie numbers, such as 1, 4, 7": (
        "Números de película, como 1, 4, 7",
        "Numéros de films, par exemple 1, 4, 7",
    ),
    "Loan history pages": (
        "Páginas del historial de préstamos",
        "Pages de l’historique des prêts",
    ),
    "Showing {first}–{last} of {count} events": (
        "Se muestran {first}–{last} de {count} movimientos",
        "Événements {first}–{last} sur {count}",
    ),
    "Page {number} of {count}": ("Página {number} de {count}", "Page {number} sur {count}"),
    "Download TSV": ("Descargar TSV", "Télécharger en TSV"),
    # Statistics.
    "Top directors": ("Directores más frecuentes", "Réalisateurs les plus fréquents"),
    "Top categories": ("Categorías más frecuentes", "Catégories les plus fréquentes"),
    "Top countries": ("Países más frecuentes", "Pays les plus fréquents"),
    "Rating distribution": ("Distribución de las puntuaciones", "Répartition des notes"),
    "Total minutes": ("Minutos en total", "Total de minutes"),
    "No data": ("Sin datos", "Aucune donnée"),
    "Show every value": ("Mostrar todos los valores", "Afficher toutes les valeurs"),
    "Hide empty months": ("Ocultar los meses vacíos", "Masquer les mois vides"),
    "Selected movie numbers, such as 1, 4, 7": (
        "Números de las películas seleccionadas, como 1, 4, 7",
        "Numéros des films sélectionnés, par exemple 1, 4, 7",
    ),
    "Scrollable chart": ("Gráfico desplazable", "Graphique défilant"),
    "Scrollable table": ("Tabla desplazable", "Tableau défilant"),
    "Download": ("Descargar", "Télécharger"),
    "First {shown} of {count} rows. The CSV file has them all.": (
        "Primeras {shown} de {count} filas. El archivo CSV las contiene todas.",
        "Les {shown} premières lignes sur {count}. Le fichier CSV les contient toutes.",
    ),
    "The tables below count the whole text of each field.": (
        "Las tablas siguientes cuentan el texto completo de cada campo.",
        "Les tableaux ci-dessous comptent le texte entier de chaque champ.",
    ),
    "{minutes} minutes": ("{minutes} minutos", "{minutes} minutes"),
    "{year}s": ("Años {year}", "Années {year}"),
    "Movies without a value first": (
        "Películas sin valor primero",
        "Films sans valeur en premier",
    ),
    "Put groups of one movie together": (
        "Juntar los grupos de una sola película",
        "Réunir les groupes d’un seul film",
    ),
    "Show only the list of groups": (
        "Mostrar solo la lista de grupos",
        "Afficher seulement la liste des groupes",
    ),
    "Hide the number of movies": ("Ocultar el número de películas", "Masquer le nombre de films"),
    "Rounding": ("Redondeo", "Arrondi"),
    # Preferences, reports, help and information.
    "These settings apply to this browser only. They are used when you open the catalog without "
    "choosing other display settings.": (
        "Estos ajustes solo se aplican a este navegador. Se usan al abrir el catálogo sin elegir "
        "otras opciones de presentación.",
        "Ces réglages s’appliquent seulement à ce navigateur. Ils servent quand vous ouvrez le "
        "catalogue sans choisir d’autres options d’affichage.",
    ),
    "Pages and reports": ("Páginas e informes", "Pages et rapports"),
    "Same as the browser": ("El del navegador", "Celle du navigateur"),
    "Pictures dropped on a movie": (
        "Imágenes soltadas sobre una película",
        "Images déposées sur un film",
    ),
    "Ask every time": ("Preguntar siempre", "Toujours demander"),
    "Save preferences": ("Guardar preferencias", "Enregistrer les préférences"),
    "Use the standard settings": ("Usar los ajustes estándar", "Utiliser les réglages standard"),
    "Custom title, such as [OriginalTitle] - [Year]": (
        "Título personalizado, como [OriginalTitle] - [Year]",
        "Titre personnalisé, par exemple [OriginalTitle] - [Year]",
    ),
    "Articles, separated by spaces": (
        "Artículos, separados por espacios",
        "Articles, séparés par des espaces",
    ),
    "Preview report": ("Vista previa del informe", "Aperçu du rapport"),
    "Filtered": ("Filtradas", "Filtrés"),
    "Nothing else": ("Nada más", "Rien d’autre"),
    "Keyboard shortcuts": ("Atajos de teclado", "Raccourcis clavier"),
    "Use Tab to focus the catalog area, then press a key below.": (
        "Usa Tab para ir a la zona del catálogo y pulsa una de estas teclas.",
        "Utilisez Tab pour aller dans la zone du catalogue, puis appuyez sur une de ces touches.",
    ),
    "Add movie when signed in": (
        "Añadir una película, con la sesión iniciada",
        "Ajouter un film, une fois connecté",
    ),
    "Search, filter, sort and group movies under More filters.": (
        "Busca, filtra, ordena y agrupa películas en Más filtros.",
        "Cherchez, filtrez, triez et groupez les films sous Plus de filtres.",
    ),
    "Choose the layout, columns and order you start with.": (
        "Elige el diseño, las columnas y el orden iniciales.",
        "Choisissez la disposition, les colonnes et l’ordre de départ.",
    ),
    "Print all, checked, filtered or selected movies.": (
        "Imprime todas las películas, o las marcadas, filtradas o seleccionadas.",
        "Imprimez tous les films, ou les films cochés, filtrés ou sélectionnés.",
    ),
    "See who has which movies. Editors can lend and return them.": (
        "Consulta quién tiene cada película. Los editores pueden prestarlas y devolverlas.",
        "Voyez qui a quels films. Les éditeurs peuvent les prêter et enregistrer leur retour.",
    ),
    "See totals and the most common values.": (
        "Consulta los totales y los valores más frecuentes.",
        "Voyez les totaux et les valeurs les plus fréquentes.",
    ),
    "Use the catalog page from the keyboard.": (
        "Usa la página del catálogo con el teclado.",
        "Utilisez la page du catalogue au clavier.",
    ),
    "Create a movie. Default values fill in the form.": (
        "Crea una película. Los valores predeterminados rellenan el formulario.",
        "Créez un film. Les valeurs par défaut remplissent le formulaire.",
    ),
    "Tick movies in the table to change, copy, export or print them together.": (
        "Marca películas en la tabla para cambiarlas, copiarlas, exportarlas o imprimirlas juntas.",
        "Cochez des films dans le tableau pour les modifier, copier, exporter ou imprimer "
        "ensemble.",
    ),
    "Import, export, back up, renumber, and change pictures and custom fields. Undo and redo are "
    "there too.": (
        "Importa, exporta, haz copias de seguridad, renumera y cambia imágenes y campos "
        "personalizados. También puedes deshacer y rehacer.",
        "Importez, exportez, sauvegardez, renumérotez et modifiez les images et les champs "
        "personnalisés. Annuler et rétablir s’y trouvent aussi.",
    ),
    "Sign in as an editor to change the catalog.": (
        "Inicia sesión como editor para cambiar el catálogo.",
        "Connectez-vous comme éditeur pour modifier le catalogue.",
    ),
    "Editing": ("Edición", "Modification"),
    "This server is read-only.": (
        "Este servidor es de solo lectura.",
        "Ce serveur est en lecture seule.",
    ),
    "Guides on GitHub": ("Guías en GitHub (en inglés)", "Guides sur GitHub (en anglais)"),
    "Getting started": ("Primeros pasos", "Premiers pas"),
    "Web interface": ("Interfaz web", "Interface web"),
    "Common tasks": ("Tareas habituales", "Tâches courantes"),
    "Moving from Ant Movie Catalog": (
        "Cambiar desde Ant Movie Catalog",
        "Passer d’Ant Movie Catalog",
    ),
    "Project page": ("Página del proyecto", "Page du projet"),
    "Version {number}": ("Versión {number}", "Version {number}"),
    "All releases": ("Todas las versiones", "Toutes les versions"),
    "AMC Python {version} is available.": (
        "AMC Python {version} está disponible.",
        "AMC Python {version} est disponible.",
    ),
    "Open the release": ("Abrir la página de la versión", "Ouvrir la page de la version"),
    "Update it on the computer that runs this server.": (
        "Actualízalo en el ordenador donde funciona este servidor.",
        "Mettez-le à jour sur l’ordinateur qui héberge ce serveur.",
    ),
    # Error pages.
    "Error {code}": ("Error {code}", "Erreur {code}"),
    "Nothing matches the given URI": (
        "No hay nada en esta dirección.",
        "Il n’y a rien à cette adresse.",
    ),
    "Forbidden": ("Acceso denegado", "Accès refusé"),
    "Request forbidden -- authorization will not help": (
        "No tienes permiso para esta página.",
        "Vous n’avez pas accès à cette page.",
    ),
    "Bad Request": ("Petición no válida", "Requête incorrecte"),
    "Bad request syntax or unsupported method": (
        "El servidor no entendió la petición.",
        "Le serveur n’a pas compris la requête.",
    ),
    "Method Not Allowed": ("Método no permitido", "Méthode non autorisée"),
    "Specified method is invalid for this resource": (
        "Esta página no admite la petición.",
        "Cette page n’accepte pas la requête.",
    ),
    "Unprocessable Entity": ("No se pudo procesar la petición", "Requête non traitée"),
    "Unprocessable Content": ("No se pudo procesar la petición", "Requête non traitée"),
    "Server is not able to process the contained instructions": (
        "El servidor no puede procesar estos datos.",
        "Le serveur ne peut pas traiter ces données.",
    ),
    "Conflict": ("Conflicto", "Conflit"),
    "Request conflict": (
        "La petición no encaja con el estado actual.",
        "La requête ne correspond pas à l’état actuel.",
    ),
    "Invalid form token": ("El formulario ya no es válido", "Le formulaire n’est plus valide"),
    "Invalid form submission": (
        "Los datos del formulario no son válidos",
        "Les données du formulaire sont incorrectes",
    ),
    "invalid catalog query": ("La búsqueda no es válida", "La recherche est incorrecte"),
    "search query is too long": ("La búsqueda es demasiado larga", "La recherche est trop longue"),
    "invalid history page": (
        "La página del historial no es válida",
        "La page de l’historique est incorrecte",
    ),
    "loan history could not be read": (
        "No se pudo leer el historial de préstamos",
        "Impossible de lire l’historique des prêts",
    ),
    "loan history could not be exported": (
        "No se pudo exportar el historial de préstamos",
        "Impossible d’exporter l’historique des prêts",
    ),
    "poster is not available": ("La imagen no está disponible", "L’image n’est pas disponible"),
    "poster could not be served": (
        "No se pudo mostrar la imagen",
        "Impossible d’afficher l’image",
    ),
    "Catalog is unavailable for editing": (
        "El catálogo no se puede editar ahora",
        "Le catalogue ne peut pas être modifié maintenant",
    ),
    "This form came from another address": (
        "Este formulario viene de otra dirección",
        "Ce formulaire vient d’une autre adresse",
    ),
    "Open the page again and retry. Behind a proxy, let the proxy pass on the Host header.": (
        "Abre la página de nuevo y vuelve a intentarlo. Si hay un proxy, debe transmitir la "
        "cabecera Host.",
        "Rouvrez la page et réessayez. Derrière un proxy, celui-ci doit transmettre l’en-tête "
        "Host.",
    ),
    "Unknown host name": ("Nombre de servidor desconocido", "Nom de serveur inconnu"),
    "Open this server with the address 127.0.0.1 or localhost. Behind a proxy, let the proxy "
    "listen on another port.": (
        "Abre este servidor con la dirección 127.0.0.1 o localhost. Si hay un proxy, debe usar "
        "otro puerto.",
        "Ouvrez ce serveur avec l’adresse 127.0.0.1 ou localhost. Derrière un proxy, celui-ci "
        "doit utiliser un autre port.",
    ),
}
