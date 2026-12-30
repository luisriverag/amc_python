"""Spanish and French versions of the messages that people meet most."""

ERROR_TEXTS = {
    "Too many clipboard fields": (
        "Demasiados campos en el portapapeles",
        "Trop de champs dans le presse-papiers",
    ),
    "Duplicate clipboard field": (
        "Campo duplicado en el portapapeles",
        "Champ en double dans le presse-papiers",
    ),
    "Clipboard record too large": (
        "El registro del portapapeles es demasiado grande",
        "Enregistrement du presse-papiers trop volumineux",
    ),
    # Files and folders of the computer.
    "The file or folder does not exist.": (
        "El archivo o la carpeta no existe.",
        "Le fichier ou le dossier n’existe pas.",
    ),
    "This program may not read or change the file.": (
        "Este programa no tiene permiso para leer o cambiar el archivo.",
        "Ce programme n’a pas le droit de lire ou de modifier le fichier.",
    ),
    "The disk is full.": ("El disco está lleno.", "Le disque est plein."),
    "The disk is read-only.": ("El disco es de solo lectura.", "Le disque est en lecture seule."),
    "This is a folder, not a file.": (
        "Esto es una carpeta, no un archivo.",
        "Ceci est un dossier, pas un fichier.",
    ),
    "This is not a folder.": ("Esto no es una carpeta.", "Ceci n’est pas un dossier."),
    "The file exists already.": ("El archivo ya existe.", "Le fichier existe déjà."),
    "The file name is too long.": (
        "El nombre del archivo es demasiado largo.",
        "Le nom du fichier est trop long.",
    ),
    # Opening and saving.
    "No readable automatic snapshot found.": (
        "No se encontró ninguna copia automática legible.",
        "Aucune copie automatique lisible n’a été trouvée.",
    ),
    "unsupported export format: {format}": (
        "Formato de exportación no admitido: {format}",
        "Format d’exportation non pris en charge : {format}",
    ),
    "This catalog changed on disk while opening. Reload it.": (
        "El catálogo cambió en el disco mientras se abría. Vuelve a cargarlo.",
        "Le catalogue a changé sur le disque pendant l’ouverture. Rechargez-le.",
    ),
    "Choose a new file for the recovered catalog.": (
        "Elige un archivo nuevo para el catálogo recuperado.",
        "Choisissez un nouveau fichier pour le catalogue récupéré.",
    ),
    "Use the original catalog extension for recovery.": (
        "Usa la extensión original del catálogo para la recuperación.",
        "Utilisez l’extension d’origine du catalogue pour la récupération.",
    ),
    "This catalog is not in its folder any more. It was moved or deleted, or its drive is "
    "disconnected. The movies are still here: use Save As to keep them.": (
        "El catálogo ya no está en su carpeta. Se movió, se eliminó o su unidad está "
        "desconectada. Las películas siguen aquí: usa Guardar como para conservarlas.",
        "Le catalogue n’est plus dans son dossier. Il a été déplacé ou supprimé, ou son disque "
        "est déconnecté. Les films sont toujours ici : utilisez Enregistrer sous pour les garder.",
    ),
    "This catalog is not in its folder any more. It was moved or deleted, or its drive is "
    "disconnected. Use Save As to keep a copy.": (
        "El catálogo ya no está en su carpeta. Se movió, se eliminó o su unidad está "
        "desconectada. Usa Guardar como para conservar una copia.",
        "Le catalogue n’est plus dans son dossier. Il a été déplacé ou supprimé, ou son disque "
        "est déconnecté. Utilisez Enregistrer sous pour garder une copie.",
    ),
    "This catalog changed on disk. Reload it or use Save As to keep a separate copy.": (
        "El catálogo cambió en el disco. Vuelve a cargarlo o usa Guardar como para conservar "
        "otra copia.",
        "Le catalogue a changé sur le disque. Rechargez-le ou utilisez Enregistrer sous pour "
        "garder une copie séparée.",
    ),
    "Cannot lock this catalog for writing. Retry after the other save.": (
        "No se puede reservar el catálogo para escribir. Vuelve a intentarlo cuando termine el "
        "otro guardado.",
        "Impossible de réserver le catalogue pour l’écriture. Réessayez après l’autre "
        "enregistrement.",
    ),
    "Older AMC catalogs are read-only; save a copy before editing.": (
        "Los catálogos AMC antiguos son de solo lectura; guarda una copia antes de editar.",
        "Les anciens catalogues AMC sont en lecture seule ; enregistrez une copie avant de les "
        "modifier.",
    ),
    "{kind} catalogs are read-only; save as an native AMC or JSON catalog before editing": (
        "Los catálogos {kind} son de solo lectura; guárdalos como catálogo AMC o JSON antes de "
        "editar",
        "Les catalogues {kind} sont en lecture seule ; enregistrez-les en AMC ou JSON avant de "
        "les modifier",
    ),
    "Choose a new filename. Existing catalogs are never replaced here.": (
        "Elige un nombre de archivo nuevo. Aquí nunca se reemplazan catálogos existentes.",
        "Choisissez un nouveau nom de fichier. Les catalogues existants ne sont jamais remplacés "
        "ici.",
    ),
    "source and destination catalog paths must differ": (
        "El catálogo de origen y el de destino deben ser archivos distintos.",
        "Le catalogue source et le catalogue de destination doivent être des fichiers différents.",
    ),
    "Keep the ending {suffix} for a copy of this file.": (
        "Conserva la terminación {suffix} para una copia de este archivo.",
        "Gardez la terminaison {suffix} pour une copie de ce fichier.",
    ),
    "This XML file is not from a program that AMC Python knows. It reads Ant Movie Catalog, DVD "
    "Profiler, GCstar and Kodi files.": (
        "Este archivo XML no es de un programa que AMC Python conozca. Lee archivos de Ant Movie "
        "Catalog, DVD Profiler, GCstar y Kodi.",
        "Ce fichier XML ne vient pas d’un programme connu d’AMC Python. Il lit les fichiers "
        "d’Ant Movie Catalog, DVD Profiler, GCstar et Kodi.",
    ),
    "invalid catalog XML: the file is empty": (
        "El catálogo XML no es válido: el archivo está vacío",
        "Le catalogue XML est incorrect : le fichier est vide",
    ),
    "invalid catalog XML: {error}": (
        "El catálogo XML no es válido: {error}",
        "Le catalogue XML est incorrect : {error}",
    ),
    "catalog JSON is nested too deeply": (
        "El catálogo JSON tiene demasiados niveles",
        "Le catalogue JSON a trop de niveaux",
    ),
    "catalog JSON must contain a list of movies": (
        "El catálogo JSON debe contener una lista de películas",
        "Le catalogue JSON doit contenir une liste de films",
    ),
    "catalog JSON metadata must be an object": (
        "Los ajustes del catálogo JSON no son válidos",
        "Les réglages du catalogue JSON sont incorrects",
    ),
    "This is not a complete JSON catalog. It may be damaged or cut off. {text}": (
        "Este catálogo JSON no está completo. Puede estar dañado o cortado. {text}",
        "Ce catalogue JSON n’est pas complet. Il est peut-être endommagé ou coupé. {text}",
    ),
    "This is not a readable catalog. ({error})": (
        "Este catálogo no se puede leer. ({error})",
        "Ce catalogue n’est pas lisible. ({error})",
    ),
    "duplicate JSON object member: '{name}'": (
        "Nombre repetido en el archivo JSON: '{name}'",
        "Nom en double dans le fichier JSON : '{name}'",
    ),
    "invalid movie at index {number}: {error}": (
        "La película en la posición {number} no es válida: {error}",
        "Le film en position {number} est incorrect : {error}",
    ),
    "XML file exceeds size limit: {size} > {limit}": (
        "El archivo XML es demasiado grande: {size} > {limit}",
        "Le fichier XML est trop grand : {size} > {limit}",
    ),
    "CSV file exceeds size limit: {size} > {limit}": (
        "El archivo CSV es demasiado grande: {size} > {limit}",
        "Le fichier CSV est trop grand : {size} > {limit}",
    ),
    "AMC cannot preserve this catalog's metadata. Use a JSON catalog.": (
        "El formato AMC no puede conservar los ajustes de este catálogo. Usa un catálogo JSON.",
        "Le format AMC ne peut pas garder les réglages de ce catalogue. Utilisez un catalogue "
        "JSON.",
    ),
    "AMC cannot store this text in Windows-1252. Use a JSON catalog.": (
        "El formato AMC no puede guardar este texto en Windows-1252. Usa un catálogo JSON.",
        "Le format AMC ne peut pas enregistrer ce texte en Windows-1252. Utilisez un catalogue "
        "JSON.",
    ),
    "AMC cannot preserve the display title for movie {number}. Edit its original or translated "
    "title, or use a JSON catalog.": (
        "El formato AMC no puede conservar el título mostrado de la película {number}. Edita su "
        "título original o traducido, o usa un catálogo JSON.",
        "Le format AMC ne peut pas garder le titre affiché du film {number}. Modifiez son titre "
        "original ou traduit, ou utilisez un catalogue JSON.",
    ),
    "AMC cannot preserve {name} for movie {number}. Use a JSON catalog for this value.": (
        "El formato AMC no puede conservar {name} de la película {number}. Usa un catálogo JSON "
        "para este valor.",
        "Le format AMC ne peut pas garder {name} pour le film {number}. Utilisez un catalogue "
        "JSON pour cette valeur.",
    ),
    "XML picture sidecar already exists with different bytes: {name}": (
        "Ya existe otro archivo de imagen con el nombre {name}",
        "Un autre fichier image porte déjà le nom {name}",
    ),
    "file does not have a recognized native AMC header": (
        "Este archivo no es un catálogo AMC, o está dañado.",
        "Ce fichier n’est pas un catalogue AMC, ou il est endommagé.",
    ),
    "truncated native AMC header: expected {size} bytes, found {found}": (
        "El catálogo AMC está cortado: el comienzo ocupa {size} bytes y hay {found}",
        "Le catalogue AMC est coupé : le début compte {size} octets, il y en a {found}",
    ),
    "native catalog exceeds file-size limit: {size} > {limit}": (
        "El catálogo AMC es demasiado grande: {size} > {limit}",
        "Le catalogue AMC est trop grand : {size} > {limit}",
    ),
    "truncated native string length": (
        "El catálogo AMC está cortado o dañado (longitud de un texto).",
        "Le catalogue AMC est coupé ou endommagé (longueur d’un texte).",
    ),
    "truncated native string value": (
        "El catálogo AMC está cortado o dañado (un texto).",
        "Le catalogue AMC est coupé ou endommagé (un texte).",
    ),
    "invalid native string length: {size}": (
        "El catálogo AMC está dañado (longitud de texto {size}).",
        "Le catalogue AMC est endommagé (longueur de texte {size}).",
    ),
    "truncated native {name}": (
        "El catálogo AMC está cortado o dañado ({name}).",
        "Le catalogue AMC est coupé ou endommagé ({name}).",
    ),
    "invalid native boolean: {value}": (
        "El catálogo AMC está dañado (valor sí o no {value}).",
        "Le catalogue AMC est endommagé (valeur oui ou non {value}).",
    ),
    "invalid native {name} count: {count}": (
        "El catálogo AMC está dañado ({name}, cantidad {count}).",
        "Le catalogue AMC est endommagé ({name}, nombre {count}).",
    ),
    "invalid native picture size: {size}": (
        "El catálogo AMC está dañado (tamaño de imagen {size}).",
        "Le catalogue AMC est endommagé (taille d’image {size}).",
    ),
    "invalid native movie value: {error}": (
        "El catálogo AMC tiene un valor no válido: {error}",
        "Le catalogue AMC contient une valeur incorrecte : {error}",
    ),
    "invalid legacy native movie value: {error}": (
        "El catálogo AMC tiene un valor no válido: {error}",
        "Le catalogue AMC contient une valeur incorrecte : {error}",
    ),
    "truncated legacy native movie record": (
        "El catálogo AMC antiguo está cortado o dañado (una película).",
        "L’ancien catalogue AMC est coupé ou endommagé (un film).",
    ),
    "unsupported native AMC version: '{version}'": (
        "Versión de catálogo AMC no admitida: '{version}'",
        "Version de catalogue AMC non prise en charge : '{version}'",
    ),
    "cannot decode native string using {encoding}: {error}": (
        "No se puede leer un texto con la codificación {encoding}: {error}",
        "Impossible de lire un texte avec l’encodage {encoding} : {error}",
    ),
    "cannot encode native {name} using {encoding}: {error}": (
        "No se puede guardar {name} con la codificación {encoding}: {error}",
        "Impossible d’enregistrer {name} avec l’encodage {encoding} : {error}",
    ),
    "movie {number} {name} must be YYYY-MM-DD for AMC export": (
        "Película {number}: {name} debe tener la forma AAAA-MM-DD para exportar en AMC",
        "Film {number} : {name} doit avoir la forme AAAA-MM-JJ pour l’exportation AMC",
    ),
    "native catalog exceeds movie-count limit": (
        "El catálogo AMC tiene demasiadas películas",
        "Le catalogue AMC contient trop de films",
    ),
    "native picture exceeds picture-size limit": (
        "Una imagen es demasiado grande para un catálogo AMC",
        "Une image est trop grande pour un catalogue AMC",
    ),
    # Changes to movies.
    "Select movies first.": (
        "Selecciona primero las películas.",
        "Sélectionnez d’abord des films.",
    ),
    "Select one movie.": ("Selecciona una película.", "Sélectionnez un film."),
    "Select exactly one movie.": ("Selecciona una sola película.", "Sélectionnez un seul film."),
    "Select one Extra first.": (
        "Selecciona primero un extra.",
        "Sélectionnez d’abord un supplément.",
    ),
    "nothing to undo": ("No hay nada que deshacer", "Il n’y a rien à annuler"),
    "nothing to redo": ("No hay nada que rehacer", "Il n’y a rien à rétablir"),
    "Select an available history step": (
        "Selecciona un paso disponible del historial",
        "Sélectionnez une étape disponible de l’historique",
    ),
    "Catalog changed. Scan again.": (
        "El catálogo cambió. Vuelve a buscar.",
        "Le catalogue a changé. Relancez l’analyse.",
    ),
    "Catalog changed. Compare again.": (
        "El catálogo cambió. Vuelve a comparar.",
        "Le catalogue a changé. Comparez à nouveau.",
    ),
    "Source catalog changed. Compare again.": (
        "El catálogo de origen cambió. Vuelve a comparar.",
        "Le catalogue source a changé. Comparez à nouveau.",
    ),
    "Script changes a locked field. Preview again.": (
        "El guion cambia un campo protegido. Vuelve a la vista previa.",
        "Le script modifie un champ verrouillé. Relancez l’aperçu.",
    ),
    "Script changed during preview. Preview again.": (
        "El guion cambió durante la vista previa. Repítela.",
        "Le script a changé pendant l’aperçu. Relancez l’aperçu.",
    ),
    "This catalog has no such field: {name}": (
        "Este catálogo no tiene el campo {name}",
        "Ce catalogue n’a pas le champ {name}",
    ),
    "movie numbers must be integers": (
        "Los números de película deben ser enteros",
        "Les numéros de films doivent être des entiers",
    ),
    "movie numbers must be unique": (
        "Los números de película no se pueden repetir",
        "Les numéros de films doivent être différents",
    ),
    "movie numbers must be positive": (
        "Los números de película deben ser positivos",
        "Les numéros de films doivent être positifs",
    ),
    "movie number must be an integer": (
        "El número de la película debe ser un entero",
        "Le numéro du film doit être un entier",
    ),
    "movie number cannot be negative": (
        "El número de la película no puede ser negativo",
        "Le numéro du film ne peut pas être négatif",
    ),
    "starting number must be positive": (
        "El primer número debe ser positivo",
        "Le premier numéro doit être positif",
    ),
    "Choose a movie number and one way to make room for it.": (
        "Elige un número de película y una forma de dejarlo libre.",
        "Choisissez un numéro de film et une seule façon de le libérer.",
    ),
    "Choose a movie number of 1 or more.": (
        "Elige un número de película de 1 o más.",
        "Choisissez un numéro de film de 1 ou plus.",
    ),
    "Movie {number} already uses that number.": (
        "La película {number} ya usa ese número.",
        "Le film {number} utilise déjà ce numéro.",
    ),
    "Two movies would have the same number. Nothing was changed.": (
        "Dos películas tendrían el mismo número. No se cambió nada.",
        "Deux films auraient le même numéro. Rien n’a été modifié.",
    ),
    "duplicate movie number: {number}": (
        "Número de película repetido: {number}",
        "Numéro de film en double : {number}",
    ),
    "The new order must hold every movie once.": (
        "El orden nuevo debe incluir cada película una vez.",
        "Le nouvel ordre doit contenir chaque film une fois.",
    ),
    "The new order must list every Extra once.": (
        "El orden nuevo debe incluir cada extra una vez.",
        "Le nouvel ordre doit contenir chaque supplément une fois.",
    ),
    "unknown movie field: {name}": (
        "Campo de película desconocido: {name}",
        "Champ de film inconnu : {name}",
    ),
    "{label} must be a string": ("{label} debe ser un texto", "{label} doit être un texte"),
    "{label} must be an integer or null": (
        "{label} debe ser un número entero",
        "{label} doit être un nombre entier",
    ),
    "{label} must be a finite number or null": (
        "{label} debe ser un número",
        "{label} doit être un nombre",
    ),
    "rating must be between 0 and 10": (
        "La puntuación debe estar entre 0 y 10",
        "La note doit être entre 0 et 10",
    ),
    "user_rating must be between 0 and 10": (
        "Tu puntuación debe estar entre 0 y 10",
        "Votre note doit être entre 0 et 10",
    ),
    "{label} must be zero or more.": (
        "{label} debe ser cero o más.",
        "{label} doit être zéro ou plus.",
    ),
    "Default values can hold up to {count} characters.": (
        "Los valores predeterminados admiten hasta {count} caracteres.",
        "Les valeurs par défaut acceptent jusqu’à {count} caractères.",
    ),
    "Invalid default values for new movies.": (
        "Los valores predeterminados de las películas nuevas no son válidos.",
        "Les valeurs par défaut des nouveaux films sont incorrectes.",
    ),
    "Choose one of the listed color tags.": (
        "Elige una de las etiquetas de color de la lista.",
        "Choisissez une des étiquettes de couleur de la liste.",
    ),
    "Choose today or an earlier date.": (
        "Elige la fecha de hoy o una anterior.",
        "Choisissez aujourd’hui ou une date antérieure.",
    ),
    "This duplicate group has changed. Review it again.": (
        "Este grupo de duplicados cambió. Revísalo de nuevo.",
        "Ce groupe de doublons a changé. Examinez-le à nouveau.",
    ),
    "Choose a movie from the duplicate group.": (
        "Elige una película del grupo de duplicados.",
        "Choisissez un film du groupe de doublons.",
    ),
    "Check in the other copies before merging them.": (
        "Registra la devolución de las otras copias antes de fusionarlas.",
        "Enregistrez le retour des autres copies avant de les fusionner.",
    ),
    "Cannot merge a record into itself": (
        "Una película no se puede fusionar consigo misma",
        "Un film ne peut pas être fusionné avec lui-même",
    ),
    "Select one or more text fields.": (
        "Selecciona uno o más campos de texto.",
        "Sélectionnez un ou plusieurs champs de texte.",
    ),
    "Enter text to find.": ("Escribe el texto que buscas.", "Saisissez le texte à chercher."),
    "Cannot apply expression: {error}": (
        "No se puede aplicar la expresión: {error}",
        "Impossible d’appliquer l’expression : {error}",
    ),
    "Replacement is too large.": (
        "El texto nuevo es demasiado largo.",
        "Le texte de remplacement est trop long.",
    ),
    "Fields changed. Review the differences again.": (
        "Los campos cambiaron. Revisa las diferencias de nuevo.",
        "Les champs ont changé. Examinez à nouveau les différences.",
    ),
    "No eligible field differences.": (
        "No hay diferencias que se puedan aplicar.",
        "Aucune différence applicable.",
    ),
    "No changes in this session.": (
        "No hay cambios en esta sesión.",
        "Aucune modification dans cette session.",
    ),
    "Choose an existing extra.": (
        "Elige un extra existente.",
        "Choisissez un supplément existant.",
    ),
    "Enter an amount like 12.50 and a currency like EUR.": (
        "Escribe un importe como 12.50 y una moneda como EUR.",
        "Saisissez un montant comme 12.50 et une devise comme EUR.",
    ),
    "Enter a franchise and an installment from 1 to 9999": (
        "Escribe una saga y un número de entrega de 1 a 9999",
        "Saisissez une saga et un numéro d’épisode de 1 à 9999",
    ),
    "the selected movie has no URL": (
        "La película seleccionada no tiene dirección web",
        "Le film sélectionné n’a pas d’adresse web",
    ),
    "movie URL must be an absolute HTTP or HTTPS URL": (
        "La dirección de la película debe empezar por http:// o https://",
        "L’adresse du film doit commencer par http:// ou https://",
    ),
    "no web browser accepted the movie URL": (
        "Ningún navegador abrió la dirección de la película",
        "Aucun navigateur n’a ouvert l’adresse du film",
    ),
    "no web browser accepted the link": (
        "Ningún navegador abrió el enlace",
        "Aucun navigateur n’a ouvert le lien",
    ),
    "The link is neither a web address nor an existing file.": (
        "El enlace no es una dirección web ni un archivo existente.",
        "Le lien n’est ni une adresse web ni un fichier existant.",
    ),
    "Choose an existing player executable.": (
        "Elige un reproductor que exista.",
        "Choisissez un lecteur existant.",
    ),
    "Choose a movie with a local media file.": (
        "Elige una película con un archivo multimedia local.",
        "Choisissez un film avec un fichier multimédia local.",
    ),
    "Choose a supported local media file.": (
        "Elige un archivo multimedia local admitido.",
        "Choisissez un fichier multimédia local pris en charge.",
    ),
    "history limit must be a whole number": (
        "El límite del historial debe ser un número entero",
        "La limite de l’historique doit être un nombre entier",
    ),
    "history limit must be between {low} and {high}": (
        "El límite del historial debe estar entre {low} y {high}",
        "La limite de l’historique doit être entre {low} et {high}",
    ),
    "Sort by up to {count} fields.": (
        "Ordena por {count} campos como máximo.",
        "Triez par {count} champs au plus.",
    ),
    "Choose up to {count} fields to sort by.": (
        "Elige hasta {count} campos para ordenar.",
        "Choisissez jusqu’à {count} champs de tri.",
    ),
    "Choose a field to sort by.": ("Elige un campo para ordenar.", "Choisissez un champ de tri."),
    "Choose a field for descending order.": (
        "Elige un campo para el orden descendente.",
        "Choisissez un champ pour l’ordre décroissant.",
    ),
    "Choose ascending or descending order.": (
        "Elige orden ascendente o descendente.",
        "Choisissez l’ordre croissant ou décroissant.",
    ),
    "Save and reopen the catalog before sorting these Extras.": (
        "Guarda y vuelve a abrir el catálogo antes de ordenar estos extras.",
        "Enregistrez et rouvrez le catalogue avant de trier ces suppléments.",
    ),
    "XML Extras link to picture files. Save the picture and choose its path.": (
        "Los extras de XML enlazan archivos de imagen. Guarda la imagen y elige su ruta.",
        "Les suppléments XML sont liés à des fichiers image. Enregistrez l’image et choisissez "
        "son chemin.",
    ),
    # Loans.
    "catalog borrower names must be strings": (
        "Los nombres de los prestatarios deben ser texto.",
        "Les noms des emprunteurs doivent être du texte.",
    ),
    "catalog borrower names must not be empty": (
        "Los nombres de los prestatarios no pueden estar vacíos.",
        "Les noms des emprunteurs ne peuvent pas être vides.",
    ),
    "catalog borrowers must be an array": (
        "Los prestatarios deben formar una lista.",
        "Les emprunteurs doivent former une liste.",
    ),
    "catalog loan history must be an array": (
        "El historial de préstamos debe formar una lista.",
        "L’historique des prêts doit former une liste.",
    ),
    "borrower must not be empty": (
        "Escribe el nombre del prestatario",
        "Saisissez le nom de l’emprunteur",
    ),
    "borrower must be a string": (
        "El prestatario debe ser un texto",
        "L’emprunteur doit être un texte",
    ),
    "borrower already exists: {name}": (
        "El prestatario ya existe: {name}",
        "L’emprunteur existe déjà : {name}",
    ),
    "borrower still has checked-out movies: {name}": (
        "El prestatario aún tiene películas prestadas: {name}",
        "L’emprunteur a encore des films prêtés : {name}",
    ),
    "{label} cannot contain tabs or line breaks": (
        "{label} no puede contener tabulaciones ni saltos de línea",
        "{label} ne peut pas contenir de tabulations ni de sauts de ligne",
    ),
    "movie {number} is already checked out to {name}": (
        "La película {number} ya está prestada a {name}",
        "Le film {number} est déjà prêté à {name}",
    ),
    "movie {number} is not checked out": (
        "La película {number} no está prestada",
        "Le film {number} n’est pas prêté",
    ),
    "Only checked out movies can have a due date.": (
        "Solo las películas prestadas pueden tener fecha de devolución.",
        "Seuls les films prêtés peuvent avoir une date de retour.",
    ),
    "Select the movies to check in.": (
        "Selecciona las películas devueltas.",
        "Sélectionnez les films rendus.",
    ),
    "A movie changed. Reload the page and select the movies again.": (
        "Una película cambió. Recarga la página y vuelve a seleccionar las películas.",
        "Un film a changé. Rechargez la page et sélectionnez à nouveau les films.",
    ),
    "Choose a loan action.": ("Elige una acción de préstamo.", "Choisissez une action de prêt."),
    "Confirm the deletion. The number of loans may have changed.": (
        "Confirma la eliminación. El número de préstamos puede haber cambiado.",
        "Confirmez la suppression. Le nombre de prêts a peut-être changé.",
    ),
    "This borrower no longer exists.": (
        "Este prestatario ya no existe.",
        "Cet emprunteur n’existe plus.",
    ),
    # Pictures.
    "Choose a picture file.": ("Elige un archivo de imagen.", "Choisissez un fichier image."),
    "Choose at least one picture.": (
        "Elige al menos una imagen.",
        "Choisissez au moins une image.",
    ),
    "Choose how to keep the picture.": (
        "Elige cómo conservar la imagen.",
        "Choisissez comment garder l’image.",
    ),
    "Choose how to store the picture.": (
        "Elige cómo guardar la imagen.",
        "Choisissez comment enregistrer l’image.",
    ),
    "crop is only supported for embedded or copied pictures": (
        "Solo se pueden recortar las imágenes guardadas en el catálogo o copiadas",
        "Seules les images enregistrées dans le catalogue ou copiées peuvent être recadrées",
    ),
    "Choose one crop mode and supply a picture for each crop.": (
        "Elige un modo de recorte y una imagen para cada recorte.",
        "Choisissez un mode de recadrage et une image pour chaque recadrage.",
    ),
    "the combined embedded pictures exceed the byte limit": (
        "Las imágenes juntas son demasiado grandes",
        "Les images réunies sont trop grandes",
    ),
    "the combined pictures exceed the byte limit": (
        "Las imágenes juntas son demasiado grandes",
        "Les images réunies sont trop grandes",
    ),
    "uploaded picture exceeds the byte limit": (
        "La imagen es demasiado grande",
        "L’image est trop grande",
    ),
    "cropped picture exceeds the byte limit": (
        "La imagen recortada es demasiado grande",
        "L’image recadrée est trop grande",
    ),
    "unsupported uploaded picture format": (
        "El formato de la imagen no se admite",
        "Le format de l’image n’est pas pris en charge",
    ),
    "movie {number} has no picture": (
        "La película {number} no tiene imagen",
        "Le film {number} n’a pas d’image",
    ),
    "picture is not a supported image: {error}": (
        "La imagen no se puede leer: {error}",
        "L’image est illisible : {error}",
    ),
    "picture exceeds size limit for movie {number}: {size} > {limit}": (
        "La imagen de la película {number} es demasiado grande: {size} > {limit}",
        "L’image du film {number} est trop grande : {size} > {limit}",
    ),
    "picture exceeds pixel limit: {size} > {limit}": (
        "La imagen tiene demasiados píxeles: {size} > {limit}",
        "L’image a trop de pixels : {size} > {limit}",
    ),
    "Only JSON and AMC exports can store pictures.": (
        "Solo las exportaciones JSON y AMC pueden guardar imágenes.",
        "Seules les exportations JSON et AMC peuvent contenir des images.",
    ),
    "crop must contain four integers": (
        "El recorte necesita cuatro números enteros",
        "Le recadrage demande quatre nombres entiers",
    ),
    "crop coordinates must define a positive rectangle": (
        "Las coordenadas del recorte no forman un rectángulo",
        "Les coordonnées du recadrage ne forment pas un rectangle",
    ),
    "crop rectangle exceeds picture bounds": (
        "El recorte sale de la imagen",
        "Le recadrage dépasse l’image",
    ),
    "the crop selection is empty": (
        "No hay ninguna zona de recorte",
        "La zone de recadrage est vide",
    ),
    "All four crop coordinates are required.": (
        "Se necesitan las cuatro coordenadas del recorte.",
        "Les quatre coordonnées du recadrage sont nécessaires.",
    ),
    "The picture is too large.": ("La imagen es demasiado grande.", "L’image est trop grande."),
    "Picture is too large": ("La imagen es demasiado grande", "L’image est trop grande"),
    "Picture exceeds 40 megapixels": (
        "La imagen supera los 40 megapíxeles",
        "L’image dépasse 40 mégapixels",
    ),
    "The picture exceeds 40 megapixels.": (
        "La imagen supera los 40 megapíxeles.",
        "L’image dépasse 40 mégapixels.",
    ),
    "No accessible picture for this movie.": (
        "No hay ninguna imagen accesible para esta película.",
        "Aucune image accessible pour ce film.",
    ),
    "Choose a picture action.": (
        "Elige una acción para las imágenes.",
        "Choisissez une action pour les images.",
    ),
    "Choose a picture action for the export.": (
        "Elige qué hacer con las imágenes al exportar.",
        "Choisissez quoi faire des images lors de l’exportation.",
    ),
    "Choose which pictures to change.": (
        "Elige qué imágenes cambiar.",
        "Choisissez les images à modifier.",
    ),
    "Enter a maximum size or choose JPEG.": (
        "Escribe un tamaño máximo o elige JPEG.",
        "Saisissez une taille maximale ou choisissez JPEG.",
    ),
    "The pictures folder must be beside the catalog.": (
        "La carpeta de imágenes debe estar junto al catálogo.",
        "Le dossier des images doit être à côté du catalogue.",
    ),
    "The picture is not a supported image.": (
        "El formato de la imagen no se admite.",
        "Le format de l’image n’est pas pris en charge.",
    ),
    "The picture format is not supported.": (
        "El formato de la imagen no se admite.",
        "Le format de l’image n’est pas pris en charge.",
    ),
    "Animated pictures are not resized.": (
        "No se cambia el tamaño de las imágenes animadas.",
        "Les images animées ne sont pas redimensionnées.",
    ),
    "The picture could not be resized.": (
        "No se pudo cambiar el tamaño de la imagen.",
        "L’image n’a pas pu être redimensionnée.",
    ),
    "The picture is on another drive.": (
        "La imagen está en otra unidad.",
        "L’image est sur un autre disque.",
    ),
    "Choose where to copy the picture.": (
        "Elige dónde copiar la imagen.",
        "Choisissez où copier l’image.",
    ),
    "Picture sizes must be between 1 and {count} pixels.": (
        "El tamaño de las imágenes debe estar entre 1 y {count} píxeles.",
        "La taille des images doit être entre 1 et {count} pixels.",
    ),
    "XML Extras can only link to pictures.": (
        "Los extras de XML solo pueden enlazar imágenes.",
        "Les suppléments XML peuvent seulement être liés à des images.",
    ),
    "Drop one image file.": (
        "Suelta un solo archivo de imagen.",
        "Déposez un seul fichier image.",
    ),
    "Copy one image to the system clipboard first.": (
        "Copia primero una imagen al portapapeles del sistema.",
        "Copiez d’abord une image dans le presse-papiers du système.",
    ),
    "Copy one supported image file.": (
        "Copia un archivo de imagen admitido.",
        "Copiez un fichier image pris en charge.",
    ),
    "Copy a picture in AMC first.": (
        "Copia primero una imagen en AMC.",
        "Copiez d’abord une image dans AMC.",
    ),
    "Choose a separate file for the artwork.": (
        "Elige otro archivo para la carátula.",
        "Choisissez un autre fichier pour la jaquette.",
    ),
    "Enter picture sizes as whole numbers.": (
        "Escribe los tamaños de imagen como números enteros.",
        "Saisissez les tailles d’image en nombres entiers.",
    ),
    "Choose what to do with the pictures.": (
        "Elige qué hacer con las imágenes.",
        "Choisissez quoi faire des images.",
    ),
    "Choose listed parts for the picture names.": (
        "Elige partes de la lista para los nombres de las imágenes.",
        "Choisissez des éléments de la liste pour les noms des images.",
    ),
    "Separators can have up to 20 characters.": (
        "Los separadores admiten hasta 20 caracteres.",
        "Les séparateurs acceptent jusqu’à 20 caractères.",
    ),
    "Enter a picture file that is inside the catalog's folder.": (
        "Escribe un archivo de imagen que esté dentro de la carpeta del catálogo.",
        "Saisissez un fichier image situé dans le dossier du catalogue.",
    ),
    "{source}: this folder does not exist: {folder}": (
        "{source}: esta carpeta no existe: {folder}",
        "{source} : ce dossier n’existe pas : {folder}",
    ),
    "poster exceeds the web size limit": (
        "La imagen es demasiado grande para la web",
        "L’image est trop grande pour le web",
    ),
    "poster exceeds the web pixel limit": (
        "La imagen tiene demasiados píxeles para la web",
        "L’image a trop de pixels pour le web",
    ),
    "poster is not a supported image": (
        "El formato de la imagen no se admite",
        "Le format de l’image n’est pas pris en charge",
    ),
    "movie has no readable poster": (
        "La película no tiene una imagen legible",
        "Le film n’a pas d’image lisible",
    ),
    "choose a picture file": ("Elige un archivo de imagen", "Choisissez un fichier image"),
    "Choose up to {count} pictures at a time.": (
        "Elige hasta {count} imágenes a la vez.",
        "Choisissez jusqu’à {count} images à la fois.",
    ),
    # Backups and portable archives.
    "The folder {folder} is not there. Connect its drive or choose another folder. No backup was "
    "made.": (
        "La carpeta {folder} no está disponible. Conecta su unidad o elige otra carpeta. No se "
        "hizo ninguna copia.",
        "Le dossier {folder} est introuvable. Connectez son disque ou choisissez un autre "
        "dossier. Aucune sauvegarde n’a été faite.",
    ),
    "The folder {folder} is not there.": (
        "La carpeta {folder} no está disponible.",
        "Le dossier {folder} est introuvable.",
    ),
    "This backup is not there any more. Open the list again.": (
        "Esta copia ya no está. Vuelve a abrir la lista.",
        "Cette sauvegarde n’est plus là. Rouvrez la liste.",
    ),
    "The copy of the current catalog is not complete. Nothing was changed.": (
        "La copia del catálogo actual no está completa. No se cambió nada.",
        "La copie du catalogue actuel n’est pas complète. Rien n’a été modifié.",
    ),
    "This is a portable archive. Restore it to a new folder with Portable Collection.": (
        "Es un archivo portátil. Restáuralo en una carpeta nueva con Colección portátil.",
        "C’est une archive portable. Restaurez-la dans un nouveau dossier avec Collection "
        "portable.",
    ),
    "Choose a new file for the restored catalog.": (
        "Elige un archivo nuevo para el catálogo restaurado.",
        "Choisissez un nouveau fichier pour le catalogue restauré.",
    ),
    "Use the ending .json or .amc for the restored catalog.": (
        "Usa la terminación .json o .amc para el catálogo restaurado.",
        "Utilisez la terminaison .json ou .amc pour le catalogue restauré.",
    ),
    "Choose a new destination folder": (
        "Elige una carpeta de destino nueva",
        "Choisissez un nouveau dossier de destination",
    ),
    "Select an existing catalog and a new ZIP file": (
        "Selecciona un catálogo existente y un archivo ZIP nuevo",
        "Sélectionnez un catalogue existant et un nouveau fichier ZIP",
    ),
    "Choose a new ZIP file": ("Elige un archivo ZIP nuevo", "Choisissez un nouveau fichier ZIP"),
    "Keep at least one backup": ("Conserva al menos una copia", "Gardez au moins une sauvegarde"),
    "Unreadable migration archive": (
        "El archivo portátil no se puede leer",
        "L’archive portable est illisible",
    ),
    "Invalid or oversized migration archive": (
        "El archivo portátil no es válido o es demasiado grande",
        "L’archive portable est incorrecte ou trop grande",
    ),
    "Incomplete migration archive": (
        "El archivo portátil no está completo",
        "L’archive portable est incomplète",
    ),
    "{names}. Repair these links, or make the archive without these pictures.": (
        "{names}. Repara estos enlaces o crea el archivo sin estas imágenes.",
        "{names}. Réparez ces liens ou créez l’archive sans ces images.",
    ),
    "Collection exceeds 4 GiB": ("La colección supera los 4 GiB", "La collection dépasse 4 Gio"),
    "The earlier backups are not in {folder}. Its drive may not be connected. No backup was "
    "made. Start again in this folder only when you want new backups there.": (
        "Las copias anteriores no están en {folder}. Quizá su unidad no esté conectada. No se "
        "hizo ninguna copia. Empieza de nuevo en esta carpeta solo si quieres guardar allí "
        "copias nuevas.",
        "Les sauvegardes précédentes ne sont pas dans {folder}. Son disque n’est peut-être pas "
        "connecté. Aucune sauvegarde n’a été faite. Recommencez dans ce dossier seulement si "
        "vous y voulez de nouvelles sauvegardes.",
    ),
    "The archive has a link instead of a file": (
        "El archivo portátil contiene un enlace en lugar de un archivo",
        "L’archive contient un lien au lieu d’un fichier",
    ),
    "The archive needs {size} MB, and the disk has less free space.": (
        "El archivo portátil necesita {size} MB y el disco tiene menos espacio libre.",
        "L’archive a besoin de {size} Mo et le disque a moins d’espace libre.",
    ),
    "Two scripts have the name {name}.": (
        "Dos guiones tienen el nombre {name}.",
        "Deux scripts portent le nom {name}.",
    ),
    "The archive cannot hold a file with this name: {name}": (
        "El archivo portátil no admite un archivo con este nombre: {name}",
        "L’archive n’accepte pas un fichier portant ce nom : {name}",
    ),
    "The archive on the drive is not complete. No backup was made.": (
        "El archivo guardado en la unidad no está completo. No se hizo ninguna copia.",
        "L’archive sur le disque n’est pas complète. Aucune sauvegarde n’a été faite.",
    ),
    "Catalog changed during backup. Retry with the updated catalog.": (
        "El catálogo cambió durante la copia. Vuelve a intentarlo con el catálogo actualizado.",
        "Le catalogue a changé pendant la sauvegarde. Réessayez avec le catalogue à jour.",
    ),
    "Archive checksum mismatch": (
        "El archivo portátil está dañado: la suma de comprobación no coincide",
        "L’archive est endommagée : la somme de contrôle ne correspond pas",
    ),
    "Missing or external archived picture": (
        "Falta una imagen del archivo portátil o está fuera de él",
        "Une image de l’archive manque ou se trouve ailleurs",
    ),
    "Backup integrity check failed. Catalog unchanged.": (
        "La copia de seguridad no superó la comprobación. El catálogo no cambió.",
        "La vérification de la sauvegarde a échoué. Le catalogue n’a pas changé.",
    ),
    "Snapshot no longer exists.": (
        "La copia automática ya no existe.",
        "La copie automatique n’existe plus.",
    ),
    "Enter a folder name": ("Escribe un nombre de carpeta", "Saisissez un nom de dossier"),
    "Choose a new folder for the sample.": (
        "Elige una carpeta nueva para el ejemplo.",
        "Choisissez un nouveau dossier pour l’exemple.",
    ),
    "That backup name already exists.": (
        "Ya existe una copia con ese nombre.",
        "Une sauvegarde porte déjà ce nom.",
    ),
    "Confirm the restore before continuing.": (
        "Confirma la restauración antes de continuar.",
        "Confirmez la restauration avant de continuer.",
    ),
    "Open the preview of the backup first.": (
        "Abre primero la vista previa de la copia.",
        "Ouvrez d’abord l’aperçu de la sauvegarde.",
    ),
    "Use a catalog name containing letters, digits, dots, underscores or hyphens.": (
        "Usa un nombre de catálogo con letras, cifras, puntos, guiones bajos o guiones.",
        "Utilisez un nom de catalogue avec des lettres, chiffres, points, tirets bas ou traits "
        "d’union.",
    ),
    "Use a backup name containing letters, digits, dots, underscores or hyphens.": (
        "Usa un nombre de copia con letras, cifras, puntos, guiones bajos o guiones.",
        "Utilisez un nom de sauvegarde avec des lettres, chiffres, points, tirets bas ou traits "
        "d’union.",
    ),
    "Backup must be a regular file in the catalog backup directory.": (
        "La copia debe ser un archivo normal de la carpeta de copias del catálogo.",
        "La sauvegarde doit être un fichier ordinaire du dossier de sauvegarde du catalogue.",
    ),
    # Imports.
    "This catalog does not have the field {name}.": (
        "Este catálogo no tiene el campo {name}.",
        "Ce catalogue n’a pas le champ {name}.",
    ),
    "Choose what to do with the Extras of existing movies.": (
        "Elige qué hacer con los extras de las películas existentes.",
        "Choisissez quoi faire des suppléments des films existants.",
    ),
    "Choose what to do with matching movies.": (
        "Elige qué hacer con las películas que coinciden.",
        "Choisissez quoi faire des films correspondants.",
    ),
    "Choose how to match movies.": (
        "Elige cómo buscar las películas que coinciden.",
        "Choisissez comment trouver les films correspondants.",
    ),
    "An import cannot update this field: {name}": (
        "Una importación no puede actualizar este campo: {name}",
        "Une importation ne peut pas mettre à jour ce champ : {name}",
    ),
    "Choose at least one field to update.": (
        "Elige al menos un campo que actualizar.",
        "Choisissez au moins un champ à mettre à jour.",
    ),
    "Enter rows such as 1-20, 25.": (
        "Escribe filas como 1-20, 25.",
        "Saisissez des lignes comme 1-20, 25.",
    ),
    "The file has rows 1 to {total}.": (
        "El archivo tiene las filas 1 a {total}.",
        "Le fichier contient les lignes 1 à {total}.",
    ),
    "conflicting catalog metadata: {name}": (
        "Los ajustes de los catálogos no coinciden: {name}",
        "Les réglages des catalogues ne concordent pas : {name}",
    ),
    "The text encoding '{name}' is not known.": (
        "La codificación de texto '{name}' no se conoce.",
        "L’encodage de texte '{name}' est inconnu.",
    ),
    "The file does not fit the text encoding {encoding}. Choose another one, such as UTF-8, "
    "UTF-16 or Windows-1252.": (
        "El archivo no encaja con la codificación {encoding}. Elige otra, como UTF-8, UTF-16 o "
        "Windows-1252.",
        "Le fichier ne correspond pas à l’encodage {encoding}. Choisissez-en un autre, par "
        "exemple UTF-8, UTF-16 ou Windows-1252.",
    ),
    "invalid CSV file near line {number}: {error}": (
        "El archivo CSV no es válido cerca de la línea {number}: {error}",
        "Le fichier CSV est incorrect vers la ligne {number} : {error}",
    ),
    "invalid CSV file: it ends inside quotes. The file is cut off, or it uses another quote "
    "character.": (
        "El archivo CSV no es válido: termina dentro de unas comillas. Está cortado o usa otro "
        "carácter de comillas.",
        "Le fichier CSV est incorrect : il se termine entre guillemets. Il est coupé ou utilise "
        "un autre caractère de guillemet.",
    ),
    "The file has no column {name}.": (
        "El archivo no tiene la columna {name}.",
        "Le fichier n’a pas de colonne {name}.",
    ),
    "duplicate CSV header '{name}' collides with '{other}'": (
        "El encabezado CSV '{name}' se repite con '{other}'",
        "L’en-tête CSV '{name}' fait double emploi avec '{other}'",
    ),
    "invalid CSV row {number}: more values than headers": (
        "La fila {number} del CSV no es válida: hay más valores que encabezados",
        "La ligne {number} du CSV est incorrecte : elle a plus de valeurs que d’en-têtes",
    ),
    "invalid CSV row {number}: {error}": (
        "La fila {number} del CSV no es válida: {error}",
        "La ligne {number} du CSV est incorrecte : {error}",
    ),
    "The Letterboxd list has no row with headings.": (
        "La lista de Letterboxd no tiene una fila de encabezados.",
        "La liste Letterboxd n’a pas de ligne d’en-têtes.",
    ),
    "Choose comma, semicolon or tab, or enter one character as separator.": (
        "Elige coma, punto y coma o tabulación, o escribe un carácter como separador.",
        "Choisissez virgule, point-virgule ou tabulation, ou saisissez un caractère comme "
        "séparateur.",
    ),
    "Enter one character for quotes, or None.": (
        "Escribe un carácter para las comillas, o None.",
        "Saisissez un caractère pour les guillemets, ou None.",
    ),
    "Use up to {count} characters on one line to separate Extras.": (
        "Usa hasta {count} caracteres en una línea para separar los extras.",
        "Utilisez jusqu’à {count} caractères sur une ligne pour séparer les suppléments.",
    ),
    "The CSV separator must be one character.": (
        "El separador CSV debe ser un solo carácter.",
        "Le séparateur CSV doit être un seul caractère.",
    ),
    "The CSV quote must be one character.": (
        "Las comillas CSV deben ser un solo carácter.",
        "Le guillemet CSV doit être un seul caractère.",
    ),
    "Choose different characters for the separator and the quotes.": (
        "Elige caracteres distintos para el separador y las comillas.",
        "Choisissez des caractères différents pour le séparateur et les guillemets.",
    ),
    "Choose the order of day and month: auto, day or month.": (
        "Elige el orden de día y mes: auto, day o month.",
        "Choisissez l’ordre du jour et du mois : auto, day ou month.",
    ),
    "An Extra of movie {number} {problem}": (
        "Un extra de la película {number} {problem}",
        "Un supplément du film {number} {problem}",
    ),
    "contains the separator for Extras. Choose another separator.": (
        "contiene el separador de extras. Elige otro separador.",
        "contient le séparateur des suppléments. Choisissez un autre séparateur.",
    ),
    "{name} requires a valid {detail} value.": (
        "{name} necesita un valor válido de tipo {detail}.",
        "{name} demande une valeur correcte de type {detail}.",
    ),
    "real": ("número decimal", "nombre décimal"),
    "The movie “{title}” has letters that an AMC catalog cannot hold. Leave it out, or save the "
    "catalog as JSON first.": (
        "La película «{title}» tiene letras que un catálogo AMC no admite. Omítela o guarda "
        "antes el catálogo como JSON.",
        "Le film « {title} » contient des lettres qu’un catalogue AMC ne peut pas enregistrer. "
        "Écartez-le ou enregistrez d’abord le catalogue en JSON.",
    ),
    "This GCstar collection has the type '{name}'. Only movies and TV series fit.": (
        "Esta colección de GCstar es del tipo '{name}'. Solo se admiten películas y series.",
        "Cette collection GCstar est du type '{name}'. Seuls les films et les séries conviennent.",
    ),
    "The file is larger than {size} MiB.": (
        "El archivo supera los {size} MiB.",
        "Le fichier dépasse {size} Mio.",
    ),
    "The file is empty.": ("El archivo está vacío.", "Le fichier est vide."),
    "The file has a document type or entities. They can harm this computer, so it is not read.": (
        "El archivo tiene un tipo de documento o entidades. Pueden dañar este ordenador, así que "
        "no se lee.",
        "Le fichier contient un type de document ou des entités. Ils peuvent nuire à cet "
        "ordinateur, il n’est donc pas lu.",
    ),
    "This file has no movie data, only text.": (
        "Este archivo no tiene datos de películas, solo texto.",
        "Ce fichier ne contient pas de données de films, seulement du texte.",
    ),
    "This is not a complete XML file: {error}": (
        "Este archivo XML no está completo: {error}",
        "Ce fichier XML n’est pas complet : {error}",
    ),
    "Choose an NFO file.": ("Elige un archivo NFO.", "Choisissez un fichier NFO."),
    "Choose a catalog file.": (
        "Elige un archivo de catálogo.",
        "Choisissez un fichier de catalogue.",
    ),
    "Choose an AMC, XML, NFO, GCstar, SQLite, CSV, text or JSON file.": (
        "Elige un archivo AMC, XML, NFO, GCstar, SQLite, CSV, de texto o JSON.",
        "Choisissez un fichier AMC, XML, NFO, GCstar, SQLite, CSV, texte ou JSON.",
    ),
    "Enter CSV columns as Header=field, one per line.": (
        "Escribe las columnas CSV como Encabezado=campo, una por línea.",
        "Saisissez les colonnes CSV sous la forme En-tête=champ, une par ligne.",
    ),
    "Choose merge or replace.": (
        "Elige fusionar o reemplazar.",
        "Choisissez fusionner ou remplacer.",
    ),
    "This preview expired. Preview the changes again.": (
        "Esta vista previa caducó. Vuelve a ver los cambios.",
        "Cet aperçu a expiré. Affichez à nouveau l’aperçu des modifications.",
    ),
    "The catalog changed. Preview the changes again.": (
        "El catálogo cambió. Vuelve a ver los cambios.",
        "Le catalogue a changé. Affichez à nouveau l’aperçu des modifications.",
    ),
    # Media files.
    "media path is not a file: {name}": (
        "Esto no es un archivo multimedia: {name}",
        "Ceci n’est pas un fichier multimédia : {name}",
    ),
    "media path does not exist: {name}": (
        "El archivo multimedia no existe: {name}",
        "Le fichier multimédia n’existe pas : {name}",
    ),
    "media file exceeds size limit: {size} > {limit}": (
        "El archivo multimedia es demasiado grande: {size} > {limit}",
        "Le fichier multimédia est trop grand : {size} > {limit}",
    ),
    "media picture exceeds size limit: {size} > {limit}": (
        "La imagen es demasiado grande: {size} > {limit}",
        "L’image est trop grande : {size} > {limit}",
    ),
    "media picture exceeds pixel limit: {size} > {limit}": (
        "La imagen tiene demasiados píxeles: {size} > {limit}",
        "L’image a trop de pixels : {size} > {limit}",
    ),
    "invalid media picture: {name}: {error}": (
        "La imagen no es válida: {name}: {error}",
        "L’image est incorrecte : {name} : {error}",
    ),
    "media import exceeds file-count limit: {limit}": (
        "Hay demasiados archivos multimedia. El máximo es {limit}.",
        "Il y a trop de fichiers multimédias. Le maximum est {limit}.",
    ),
    "invalid disk tag pattern: {error}": (
        "La marca de disco no es válida: {error}",
        "La marque de disque est incorrecte : {error}",
    ),
    "invalid title filter pattern: {error}": (
        "El filtro de títulos no es válido: {error}",
        "Le filtre des titres est incorrect : {error}",
    ),
    "invalid WAV media file: {error}": (
        "El archivo WAV no es válido: {error}",
        "Le fichier WAV est incorrect : {error}",
    ),
    "invalid MP3 media file: no MPEG audio frame sync found": (
        "El archivo MP3 está dañado",
        "Le fichier MP3 est endommagé",
    ),
    "invalid MP4 media file: missing mvhd box": (
        "El archivo MP4 está dañado (falta mvhd)",
        "Le fichier MP4 est endommagé (mvhd manque)",
    ),
    "invalid MP4 media file: missing moov box": (
        "El archivo MP4 está dañado (falta moov)",
        "Le fichier MP4 est endommagé (moov manque)",
    ),
    "invalid MP4 media file: truncated moov box": (
        "El archivo MP4 está cortado (moov)",
        "Le fichier MP4 est coupé (moov)",
    ),
    "invalid FLAC media file: missing fLaC marker": (
        "El archivo FLAC está dañado",
        "Le fichier FLAC est endommagé",
    ),
    "invalid AIFF media file: missing FORM/AIFF marker": (
        "El archivo AIFF está dañado",
        "Le fichier AIFF est endommagé",
    ),
    "invalid Ogg media file: missing OggS marker": (
        "El archivo Ogg está dañado",
        "Le fichier Ogg est endommagé",
    ),
    "this is not a Matroska file": (
        "Esto no es un archivo Matroska",
        "Ceci n’est pas un fichier Matroska",
    ),
    "Enter a folder depth from 0 to {limit}, or leave it blank.": (
        "Escribe un nivel de carpetas de 0 a {limit}, o déjalo vacío.",
        "Saisissez un niveau de dossiers de 0 à {limit}, ou laissez vide.",
    ),
    "The list of file extensions is too long.": (
        "La lista de extensiones es demasiado larga.",
        "La liste des extensions est trop longue.",
    ),
    "Enter a disk tag of 1 to {limit} characters.": (
        "Escribe una marca de disco de 1 a {limit} caracteres.",
        "Saisissez une marque de disque de 1 à {limit} caractères.",
    ),
    "A media import cannot fill this field: {name}": (
        "Una importación multimedia no puede rellenar este campo: {name}",
        "Une importation de médias ne peut pas remplir ce champ : {name}",
    ),
    "Choose at least one field to fill.": (
        "Elige al menos un campo que rellenar.",
        "Choisissez au moins un champ à remplir.",
    ),
    "The folder name is too long.": (
        "El nombre de la carpeta es demasiado largo.",
        "Le nom du dossier est trop long.",
    ),
    "The disk tag is not a valid expression: {error}": (
        "La marca de disco no es una expresión válida: {error}",
        "La marque de disque n’est pas une expression correcte : {error}",
    ),
    "Choose one of the listed settings.": (
        "Elige uno de los ajustes de la lista.",
        "Choisissez un des réglages de la liste.",
    ),
    "The folder could not be read: {error}": (
        "No se pudo leer la carpeta: {error}",
        "Le dossier n’a pas pu être lu : {error}",
    ),
    "The pictures could not be read: {error}": (
        "No se pudieron leer las imágenes: {error}",
        "Les images n’ont pas pu être lues : {error}",
    ),
    "Select a local video file.": (
        "Selecciona un archivo de vídeo local.",
        "Sélectionnez un fichier vidéo local.",
    ),
    "Too many media files. Select a smaller folder.": (
        "Hay demasiados archivos multimedia. Selecciona una carpeta más pequeña.",
        "Trop de fichiers multimédias. Sélectionnez un dossier plus petit.",
    ),
    "Review fresh scan results before applying changes.": (
        "Revisa los resultados nuevos de la búsqueda antes de aplicar los cambios.",
        "Vérifiez les nouveaux résultats de l’analyse avant d’appliquer les modifications.",
    ),
    "Cannot inspect {name}. Check the file or disable FFprobe.": (
        "No se puede analizar {name}. Comprueba el archivo o desactiva FFprobe.",
        "Impossible d’analyser {name}. Vérifiez le fichier ou désactivez FFprobe.",
    ),
    "Choose a folder inside the configured media root.": (
        "Elige una carpeta dentro de la raíz multimedia configurada.",
        "Choisissez un dossier dans la racine multimédia configurée.",
    ),
    "A picture path leaves the configured root.": (
        "La ruta de una imagen sale de la raíz configurada.",
        "Le chemin d’une image sort de la racine configurée.",
    ),
    "A media path leaves the configured root.": (
        "La ruta de un archivo sale de la raíz configurada.",
        "Le chemin d’un média sort de la racine configurée.",
    ),
    "No matching media files were found.": (
        "No se encontraron archivos multimedia que coincidan.",
        "Aucun fichier multimédia correspondant n’a été trouvé.",
    ),
    "The catalog already has every movie in this folder.": (
        "El catálogo ya tiene todas las películas de esta carpeta.",
        "Le catalogue contient déjà tous les films de ce dossier.",
    ),
    "Enter 1 to {count} characters to find.": (
        "Escribe de 1 a {count} caracteres para buscar.",
        "Saisissez 1 à {count} caractères à chercher.",
    ),
    "A replacement cannot hold line breaks or control characters.": (
        "Una sustitución no puede tener saltos de línea ni caracteres de control.",
        "Un remplacement ne peut pas contenir de sauts de ligne ni de caractères de contrôle.",
    ),
    "The replacement uses a group that is not there: {text}": (
        "La sustitución usa un grupo que no existe: {text}",
        "Le remplacement utilise un groupe qui n’existe pas : {text}",
    ),
    "Keep up to {count} replacements.": (
        "Conserva hasta {count} sustituciones.",
        "Gardez {count} remplacements au plus.",
    ),
    "The file with replacements is too large.": (
        "El archivo de sustituciones es demasiado grande.",
        "Le fichier des remplacements est trop grand.",
    ),
    "This expression is not valid: {text} ({error})": (
        "Esta expresión no es válida: {text} ({error})",
        "Cette expression est incorrecte : {text} ({error})",
    ),
    "missing ) at position {number}": (
        "falta ) en la posición {number}",
        "il manque ) à la position {number}",
    ),
    "Write each replacement as find=replace: {text}": (
        "Escribe cada sustitución como buscar=sustituir: {text}",
        "Écrivez chaque remplacement sous la forme chercher=remplacer : {text}",
    ),
    "The file format cannot hold = in the text to find: {text}": (
        "El formato del archivo no admite = en el texto buscado: {text}",
        "Le format du fichier n’accepte pas = dans le texte cherché : {text}",
    ),
    # Exports.
    "Choose JSON, XML, CSV or AMC for a round-trip check.": (
        "Elige JSON, XML, CSV o AMC para comprobar la lectura del archivo.",
        "Choisissez JSON, XML, CSV ou AMC pour vérifier la relecture du fichier.",
    ),
    "The preview needs a title row and the Number column.": (
        "La vista previa necesita una fila de títulos y la columna Number.",
        "L’aperçu a besoin d’une ligne de titres et de la colonne Number.",
    ),
    "XML encoding is only supported for XML export": (
        "La codificación XML solo sirve para exportar en XML",
        "L’encodage XML sert seulement à l’exportation XML",
    ),
    "AMC CSV compatibility is only supported for CSV export": (
        "El formato CSV de AMC solo sirve para exportar en CSV",
        "Le format CSV d’AMC sert seulement à l’exportation CSV",
    ),
    "Column choices are only supported for spreadsheet CSV export": (
        "Las columnas solo se pueden elegir en CSV para hojas de cálculo",
        "Les colonnes se choisissent seulement en CSV pour tableur",
    ),
    "SQL choices are only supported for SQL export": (
        "Las opciones SQL solo sirven para exportar en SQL",
        "Les options SQL servent seulement à l’exportation SQL",
    ),
    "templates are only supported for HTML export": (
        "Las plantillas solo sirven para exportar en HTML",
        "Les modèles servent seulement à l’exportation HTML",
    ),
    "AMC templates can only be used with HTML export.": (
        "Las plantillas de AMC solo sirven para exportar en HTML.",
        "Les modèles AMC servent seulement à l’exportation HTML.",
    ),
    "Choose JSON, XML, CSV, HTML, SQL, AMC, or pictures.": (
        "Elige JSON, XML, CSV, HTML, SQL, AMC o imágenes.",
        "Choisissez JSON, XML, CSV, HTML, SQL, AMC ou images.",
    ),
    "Choose which pictures to copy with the page.": (
        "Elige qué imágenes copiar con la página.",
        "Choisissez les images à copier avec la page.",
    ),
    "Choose pictures to copy before setting their size.": (
        "Elige qué imágenes copiar antes de fijar su tamaño.",
        "Choisissez les images à copier avant de fixer leur taille.",
    ),
    "Choose a listed SQL option.": (
        "Elige una opción SQL de la lista.",
        "Choisissez une option SQL de la liste.",
    ),
    "Unknown CSV column: {name}": (
        "Columna CSV desconocida: {name}",
        "Colonne CSV inconnue : {name}",
    ),
    "Unknown SQL column: {name}": (
        "Columna SQL desconocida: {name}",
        "Colonne SQL inconnue : {name}",
    ),
    "Choose each CSV column once.": (
        "Elige cada columna CSV una sola vez.",
        "Choisissez chaque colonne CSV une seule fois.",
    ),
    "Choose each SQL column once.": (
        "Elige cada columna SQL una sola vez.",
        "Choisissez chaque colonne SQL une seule fois.",
    ),
    "Choose a quote character to quote every value.": (
        "Elige un carácter de comillas para ponerlas en todos los valores.",
        "Choisissez un caractère de guillemet pour entourer toutes les valeurs.",
    ),
    "Some values contain the separator or a line break. Choose a quote character.": (
        "Algunos valores contienen el separador o un salto de línea. Elige un carácter de "
        "comillas.",
        "Certaines valeurs contiennent le séparateur ou un saut de ligne. Choisissez un "
        "caractère de guillemet.",
    ),
    "The SQL date format needs a year, month or day.": (
        "El formato de fecha SQL necesita un año, un mes o un día.",
        "Le format de date SQL demande une année, un mois ou un jour.",
    ),
    "Use letters, digits and underscores in SQL table names.": (
        "Usa letras, cifras y guiones bajos en los nombres de las tablas SQL.",
        "Utilisez des lettres, chiffres et tirets bas dans les noms des tables SQL.",
    ),
    "Two custom fields share one SQL column name. Choose one of them.": (
        "Dos campos personalizados comparten un nombre de columna SQL. Elige uno de ellos.",
        "Deux champs personnalisés partagent un nom de colonne SQL. Choisissez l’un d’eux.",
    ),
    "Choose a column to update besides the movie number.": (
        "Elige una columna que actualizar además del número de la película.",
        "Choisissez une colonne à mettre à jour en plus du numéro du film.",
    ),
    "Line break text cannot end with a backslash.": (
        "El texto para los saltos de línea no puede terminar en barra invertida.",
        "Le texte des sauts de ligne ne peut pas finir par une barre oblique inverse.",
    ),
    "Use different names for the two SQL tables.": (
        "Usa nombres distintos para las dos tablas SQL.",
        "Utilisez des noms différents pour les deux tables SQL.",
    ),
    "Build the SQL date format from yyyy, yy, mm, m, dd and d. Put other letters in quotes.": (
        "Forma la fecha SQL con yyyy, yy, mm, m, dd y d. Pon las demás letras entre comillas.",
        "Composez la date SQL avec yyyy, yy, mm, m, dd et d. Mettez les autres lettres entre "
        "guillemets.",
    ),
    "Use a name of 1 to {count} characters.": (
        "Usa un nombre de 1 a {count} caracteres.",
        "Utilisez un nom de 1 à {count} caractères.",
    ),
    "Delete a saved setting first. The limit is {count}.": (
        "Elimina antes un ajuste guardado. El máximo es {count}.",
        "Supprimez d’abord un réglage enregistré. Le maximum est {count}.",
    ),
    "Delete a saved column map first. The limit is {count}.": (
        "Elimina antes unas columnas guardadas. El máximo es {count}.",
        "Supprimez d’abord des colonnes enregistrées. Le maximum est {count}.",
    ),
    "Choose a file name that ends in .svg, .png or .csv.": (
        "Elige un nombre de archivo que termine en .svg, .png o .csv.",
        "Choisissez un nom de fichier qui finit par .svg, .png ou .csv.",
    ),
    "Choose a file name that ends in .csv.": (
        "Elige un nombre de archivo que termine en .csv.",
        "Choisissez un nom de fichier qui finit par .csv.",
    ),
    "Choose another name. This file is the open catalog.": (
        "Elige otro nombre. Este archivo es el catálogo abierto.",
        "Choisissez un autre nom. Ce fichier est le catalogue ouvert.",
    ),
    "Choose a separate file.": ("Elige otro archivo.", "Choisissez un autre fichier."),
    "Choose a separate HTML file.": (
        "Elige otro archivo HTML.",
        "Choisissez un autre fichier HTML.",
    ),
    "Unknown statistics field: '{name}'.": (
        "Campo de estadísticas desconocido: '{name}'.",
        "Champ de statistiques inconnu : '{name}'.",
    ),
    "Unknown report template or language": (
        "Modelo o idioma de informe desconocido",
        "Modèle ou langue de rapport inconnu",
    ),
    "Invalid page size or margin": (
        "El tamaño de página o el margen no es válido",
        "La taille de page ou la marge est incorrecte",
    ),
    "Too much report artwork. Select fewer movies or omit pictures.": (
        "El informe tiene demasiadas imágenes. Selecciona menos películas u omite las imágenes.",
        "Le rapport contient trop d’images. Sélectionnez moins de films ou omettez les images.",
    ),
    # HTML templates.
    "HTML template exceeds size limit: {name}": (
        "La plantilla HTML es demasiado grande: {name}",
        "Le modèle HTML est trop grand : {name}",
    ),
    "HTML template exceeds size limit": (
        "La plantilla HTML es demasiado grande",
        "Le modèle HTML est trop grand",
    ),
    "HTML template is not UTF-8 text: {name}": (
        "La plantilla HTML no es texto UTF-8: {name}",
        "Le modèle HTML n’est pas du texte UTF-8 : {name}",
    ),
    "Extra pictures are only copied together with movie pictures.": (
        "Las imágenes de extras solo se copian junto con las de las películas.",
        "Les images des suppléments sont copiées seulement avec celles des films.",
    ),
    "Pictures are only resized when they are copied.": (
        "Solo se cambia el tamaño de las imágenes que se copian.",
        "Seules les images copiées sont redimensionnées.",
    ),
    "Check that Extra loops have matching begin and end markers.": (
        "Comprueba que las listas de extras tengan marcas de comienzo y de fin.",
        "Vérifiez que les listes de suppléments ont des marques de début et de fin.",
    ),
    "The export would change the catalog's own picture {name}. Choose another picture folder.": (
        "La exportación cambiaría la imagen {name} del propio catálogo. Elige otra carpeta de "
        "imágenes.",
        "L’exportation modifierait l’image {name} du catalogue lui-même. Choisissez un autre "
        "dossier d’images.",
    ),
    "Choose A4, A5 or Letter and margins of 5–40 mm.": (
        "Elige A4, A5 o Letter y márgenes de 5–40 mm.",
        "Choisissez A4, A5 ou Letter et des marges de 5–40 mm.",
    ),
    "Templates are limited to 1 MiB.": (
        "Las plantillas no pueden superar 1 MiB.",
        "Les modèles ne peuvent pas dépasser 1 Mio.",
    ),
    "Use one matching pair of movie loop markers.": (
        "Usa un solo par de marcas para la lista de películas.",
        "Utilisez une seule paire de marques pour la liste de films.",
    ),
    "Printable catalog exceeds 32 MiB. Choose a smaller layout.": (
        "El catálogo para imprimir supera los 32 MiB. Elige un diseño más pequeño.",
        "Le catalogue à imprimer dépasse 32 Mio. Choisissez une disposition plus petite.",
    ),
    "Choose a separate file for the printable page.": (
        "Elige otro archivo para la página que se imprime.",
        "Choisissez un autre fichier pour la page à imprimer.",
    ),
    "Close all HTML tags and lists before previewing.": (
        "Cierra todas las etiquetas y listas HTML antes de la vista previa.",
        "Fermez toutes les balises et listes HTML avant l’aperçu.",
    ),
    "Use one movie list in a template.": (
        "Usa una sola lista de películas en la plantilla.",
        "Utilisez une seule liste de films dans le modèle.",
    ),
    "Use 1–16384 characters and up to 64 placeholders.": (
        "Usa de 1 a 16384 caracteres y hasta 64 campos.",
        "Utilisez de 1 à 16384 caractères et jusqu’à 64 champs.",
    ),
    "The preview is too large. Use fewer placeholders.": (
        "La vista previa es demasiado grande. Usa menos campos.",
        "L’aperçu est trop grand. Utilisez moins de champs.",
    ),
    "A list cannot start inside the same kind of list.": (
        "Una lista no puede empezar dentro de otra del mismo tipo.",
        "Une liste ne peut pas commencer dans une liste du même type.",
    ),
    "Use simple formatting tags without attributes or external resources.": (
        "Usa etiquetas de formato sencillas, sin atributos ni recursos externos.",
        "Utilisez des balises de mise en forme simples, sans attributs ni ressources externes.",
    ),
    "Close each list, and the tags inside it, in order.": (
        "Cierra cada lista, y las etiquetas que contiene, en orden.",
        "Fermez chaque liste, et les balises qu’elle contient, dans l’ordre.",
    ),
    "Close the brackets of each Extra list. Use no tags in them.": (
        "Cierra los corchetes de cada lista de extras y no pongas etiquetas en ellos.",
        "Fermez les crochets de chaque liste de suppléments, sans balises à l’intérieur.",
    ),
    "Put Extra lists inside the movie list.": (
        "Pon las listas de extras dentro de la lista de películas.",
        "Placez les listes de suppléments dans la liste de films.",
    ),
    "Mismatched closing tag.": (
        "Una etiqueta de cierre no coincide.",
        "Une balise de fermeture ne correspond pas.",
    ),
    # Custom fields and lists.
    "Use letters, numbers, or underscores in the tag. Start with a letter or underscore.": (
        "Usa letras, números o guiones bajos en la etiqueta. Empieza por una letra o un guion "
        "bajo.",
        "Utilisez des lettres, chiffres ou tirets bas dans la balise. Commencez par une lettre "
        "ou un tiret bas.",
    ),
    "'{name}' is reserved for catalog data.": (
        "'{name}' está reservado para los datos del catálogo.",
        "'{name}' est réservé aux données du catalogue.",
    ),
    "Choose a native or XML definition set.": (
        "Elige el conjunto de definiciones nativo o XML.",
        "Choisissez le jeu de définitions natif ou XML.",
    ),
    "A display name is required.": (
        "Se necesita un nombre visible.",
        "Un nom affiché est nécessaire.",
    ),
    "Choose a supported custom field type.": (
        "Elige un tipo de campo personalizado admitido.",
        "Choisissez un type de champ personnalisé pris en charge.",
    ),
    "A field with tag '{name}' already exists.": (
        "Ya existe un campo con la etiqueta '{name}'.",
        "Un champ avec la balise '{name}' existe déjà.",
    ),
    "custom field '{name}' has changed": (
        "El campo personalizado '{name}' cambió",
        "Le champ personnalisé '{name}' a changé",
    ),
    "unknown custom field: {name}": (
        "Campo personalizado desconocido: {name}",
        "Champ personnalisé inconnu : {name}",
    ),
    "List choices cannot be edited for this field.": (
        "Las opciones de la lista de este campo no se pueden editar.",
        "Les choix de la liste de ce champ ne peuvent pas être modifiés.",
    ),
    "Movie {number} already stores data under '{name}'.": (
        "La película {number} ya guarda datos con el nombre '{name}'.",
        "Le film {number} contient déjà des données sous le nom '{name}'.",
    ),
    "Movie {number} has an unsupported value.": (
        "La película {number} tiene un valor no admitido.",
        "Le film {number} a une valeur non prise en charge.",
    ),
    "Movie {number} has conflicting values.": (
        "La película {number} tiene valores contradictorios.",
        "Le film {number} a des valeurs contradictoires.",
    ),
    "Movie {number}: {error}": ("Película {number}: {error}", "Film {number} : {error}"),
    "The file has a field with a tag that cannot be used: '{name}'.": (
        "El archivo tiene un campo con una etiqueta que no se puede usar: '{name}'.",
        "Le fichier contient un champ avec une balise inutilisable : '{name}'.",
    ),
    "This catalog has no custom fields.": (
        "Este catálogo no tiene campos personalizados.",
        "Ce catalogue n’a pas de champs personnalisés.",
    ),
    "Save the field definitions as an .xml file.": (
        "Guarda las definiciones de campos en un archivo .xml.",
        "Enregistrez les définitions de champs dans un fichier .xml.",
    ),
    "Choose an XML, AMC or JSON file with field definitions.": (
        "Elige un archivo XML, AMC o JSON con definiciones de campos.",
        "Choisissez un fichier XML, AMC ou JSON avec des définitions de champs.",
    ),
    "Choose a file with field definitions.": (
        "Elige un archivo con definiciones de campos.",
        "Choisissez un fichier avec des définitions de champs.",
    ),
    "This file has no custom field definitions.": (
        "Este archivo no tiene definiciones de campos personalizados.",
        "Ce fichier ne contient pas de définitions de champs personnalisés.",
    ),
    "The file defines the field '{name}' twice.": (
        "El archivo define el campo '{name}' dos veces.",
        "Le fichier définit deux fois le champ '{name}'.",
    ),
    "Choose one of the listed file properties.": (
        "Elige una de las propiedades de archivo de la lista.",
        "Choisissez une des propriétés de fichier de la liste.",
    ),
    "Use up to 100 characters on one line after the value.": (
        "Usa hasta 100 caracteres en una línea después del valor.",
        "Utilisez jusqu’à 100 caractères sur une ligne après la valeur.",
    ),
    "Use True or False for the default.": (
        "Usa True (verdadero) o False (falso) como valor predeterminado.",
        "Utilisez True (vrai) ou False (faux) comme valeur par défaut.",
    ),
    "Use True or False.": (
        "Usa True (verdadero) o False (falso).",
        "Utilisez True (vrai) ou False (faux).",
    ),
    "Use a date such as 2024-12-31, or Today.": (
        "Usa una fecha como 2024-12-31, o Today (hoy).",
        "Utilisez une date comme 2024-12-31, ou Today (aujourd’hui).",
    ),
    "Use a number for the default.": (
        "Usa un número como valor predeterminado.",
        "Utilisez un nombre comme valeur par défaut.",
    ),
    "Invalid custom field defaults.": (
        "Los valores predeterminados de los campos no son válidos.",
        "Les valeurs par défaut des champs sont incorrectes.",
    ),
    "Invalid custom field default value.": (
        "El valor predeterminado del campo no es válido.",
        "La valeur par défaut du champ est incorrecte.",
    ),
    "Field definition changed. Reopen this dialog.": (
        "La definición del campo cambió. Vuelve a abrir esta ventana.",
        "La définition du champ a changé. Rouvrez cette fenêtre.",
    ),
    "Choose a position within the field list.": (
        "Elige una posición dentro de la lista de campos.",
        "Choisissez une position dans la liste des champs.",
    ),
    "This field type cannot be changed safely.": (
        "El tipo de este campo no se puede cambiar sin riesgo.",
        "Le type de ce champ ne peut pas être modifié sans risque.",
    ),
    "Choose a supported type.": ("Elige un tipo admitido.", "Choisissez un type pris en charge."),
    "Reserved field cannot be changed.": (
        "Un campo reservado no se puede cambiar.",
        "Un champ réservé ne peut pas être modifié.",
    ),
    "The default must be a listed value.": (
        "El valor predeterminado debe estar en la lista.",
        "La valeur par défaut doit être dans la liste.",
    ),
    "Choose a listed value.": (
        "Elige un valor de la lista.",
        "Choisissez une valeur de la liste.",
    ),
    "Choose one of the listed fields.": (
        "Elige uno de los campos de la lista.",
        "Choisissez un des champs de la liste.",
    ),
    "A list can hold up to {count} values.": (
        "Una lista admite hasta {count} valores.",
        "Une liste accepte jusqu’à {count} valeurs.",
    ),
    "A suggested value can hold up to {count} plain characters.": (
        "Un valor sugerido admite hasta {count} caracteres normales.",
        "Une valeur suggérée accepte jusqu’à {count} caractères simples.",
    ),
    "{label} has no suggested values.": (
        "{label} no tiene valores sugeridos.",
        "{label} n’a pas de valeurs suggérées.",
    ),
    "The file with suggestion lists is too large.": (
        "El archivo de listas de sugerencias es demasiado grande.",
        "Le fichier des listes de suggestions est trop grand.",
    ),
    "The file with suggestion lists is not valid.": (
        "El archivo de listas de sugerencias no es válido.",
        "Le fichier des listes de suggestions est incorrect.",
    ),
    "This server has no file for suggestion lists.": (
        "Este servidor no tiene un archivo de listas de sugerencias.",
        "Ce serveur n’a pas de fichier de listes de suggestions.",
    ),
    "Keep up to {count} articles.": (
        "Conserva hasta {count} artículos.",
        "Gardez {count} articles au plus.",
    ),
    "Choose one of the listed titles.": (
        "Elige uno de los títulos de la lista.",
        "Choisissez un des titres de la liste.",
    ),
    "Choose what to do with articles.": (
        "Elige qué hacer con los artículos.",
        "Choisissez quoi faire des articles.",
    ),
    "A custom title can hold up to {count} characters on one line.": (
        "Un título personalizado admite hasta {count} caracteres en una línea.",
        "Un titre personnalisé accepte jusqu’à {count} caractères sur une ligne.",
    ),
    "Write a custom title, such as [OriginalTitle] - [Year].": (
        "Escribe un título personalizado, como [OriginalTitle] - [Year].",
        "Saisissez un titre personnalisé, par exemple [OriginalTitle] - [Year].",
    ),
    "This is not a single word: {text}": (
        "Esto no es una sola palabra: {text}",
        "Ce n’est pas un seul mot : {text}",
    ),
    "A command can have up to {count} keys.": (
        "Un comando admite hasta {count} teclas.",
        "Une commande accepte jusqu’à {count} touches.",
    ),
    "Each search address needs a name and an address.": (
        "Cada dirección de búsqueda necesita un nombre y una dirección.",
        "Chaque adresse de recherche demande un nom et une adresse.",
    ),
    "Enter a name of 1 to {count} characters.": (
        "Escribe un nombre de 1 a {count} caracteres.",
        "Saisissez un nom de 1 à {count} caractères.",
    ),
    "{name}: the address is too long or has spaces or backslashes.": (
        "{name}: la dirección es demasiado larga o tiene espacios o barras invertidas.",
        "{name} : l’adresse est trop longue ou contient des espaces ou des barres obliques "
        "inverses.",
    ),
    "{name}: the address must start with http:// or https://.": (
        "{name}: la dirección debe empezar por http:// o https://.",
        "{name} : l’adresse doit commencer par http:// ou https://.",
    ),
    "{name}: write the website name without fields or a user name.": (
        "{name}: escribe el nombre del sitio sin campos ni nombre de usuario.",
        "{name} : saisissez le nom du site sans champs ni nom d’utilisateur.",
    ),
    "{name}: this is not a valid address.": (
        "{name}: la dirección no es válida.",
        "{name} : l’adresse est incorrecte.",
    ),
    "Keep up to {count} search addresses.": (
        "Conserva hasta {count} direcciones de búsqueda.",
        "Gardez {count} adresses de recherche au plus.",
    ),
    "Give each search address a different name.": (
        "Da un nombre distinto a cada dirección de búsqueda.",
        "Donnez un nom différent à chaque adresse de recherche.",
    ),
    # Searching, grouping and choices of the catalog page.
    "Search expression exceeds 1,024 characters.": (
        "La expresión de búsqueda supera los 1024 caracteres.",
        "L’expression de recherche dépasse 1024 caractères.",
    ),
    "Search expression has too many terms.": (
        "La expresión de búsqueda tiene demasiados términos.",
        "L’expression de recherche contient trop de termes.",
    ),
    "Expected a field or value, got '{text}'.": (
        "Se esperaba un campo o un valor, no '{text}'.",
        "Un champ ou une valeur est attendu, pas '{text}'.",
    ),
    "Unexpected token '{text}'.": ("No se esperaba '{text}'.", "'{text}' n’est pas attendu ici."),
    "Unrecognized expression at character {number}.": (
        "No se entiende la expresión en el carácter {number}.",
        "L’expression n’est pas comprise au caractère {number}.",
    ),
    "Unexpected end of search expression.": (
        "La expresión de búsqueda termina antes de tiempo.",
        "L’expression de recherche se termine trop tôt.",
    ),
    "Expected '{text}' in search function.": (
        "Falta '{text}' en la función de búsqueda.",
        "Il manque '{text}' dans la fonction de recherche.",
    ),
    "Unknown search field {name}.": (
        "Campo de búsqueda desconocido: {name}.",
        "Champ de recherche inconnu : {name}.",
    ),
    "Unsupported comparison '{text}'.": (
        "Comparación no admitida: '{text}'.",
        "Comparaison non prise en charge : '{text}'.",
    ),
    "Expected a closing parenthesis.": (
        "Falta un paréntesis de cierre.",
        "Il manque une parenthèse fermante.",
    ),
    "Choose one of the listed group fields.": (
        "Elige uno de los campos de grupo de la lista.",
        "Choisissez un des champs de groupe de la liste.",
    ),
    "Choose one of the listed group options.": (
        "Elige una de las opciones de grupo de la lista.",
        "Choisissez une des options de groupe de la liste.",
    ),
    "unknown web sort field: {name}": (
        "Campo de orden desconocido: {name}",
        "Champ de tri inconnu : {name}",
    ),
    "web page must be positive": (
        "El número de página debe ser positivo",
        "Le numéro de page doit être positif",
    ),
    "history page must be positive": (
        "El número de página debe ser positivo",
        "Le numéro de page doit être positif",
    ),
    "unsupported web page size": (
        "Tamaño de página no admitido",
        "Taille de page non prise en charge",
    ),
    "unknown web layout": ("Diseño desconocido", "Disposition inconnue"),
    "unknown or duplicate table column": (
        "Columna desconocida o repetida",
        "Colonne inconnue ou répétée",
    ),
    "invalid secondary sort field": (
        "El segundo campo de orden no es válido",
        "Le deuxième champ de tri est incorrect",
    ),
    "invalid search, pagination or sort direction": (
        "La búsqueda, la página o el orden no es válido",
        "La recherche, la page ou l’ordre est incorrect",
    ),
    "Choose one of the listed page sizes.": (
        "Elige uno de los tamaños de página de la lista.",
        "Choisissez une des tailles de page de la liste.",
    ),
    "Choose one of the listed sort fields.": (
        "Elige uno de los campos de orden de la lista.",
        "Choisissez un des champs de tri de la liste.",
    ),
    "Choose distinct table columns.": (
        "Elige columnas de tabla distintas.",
        "Choisissez des colonnes de tableau différentes.",
    ),
    "Choose distinct column names in the desired order.": (
        "Elige nombres de columna distintos en el orden deseado.",
        "Choisissez des noms de colonnes différents dans l’ordre voulu.",
    ),
    "Enter distinct column widths between 48 and 800 pixels.": (
        "Escribe anchos de columna distintos, entre 48 y 800 píxeles.",
        "Saisissez des largeurs de colonnes différentes, entre 48 et 800 pixels.",
    ),
    "These preferences are too long to store.": (
        "Estas preferencias son demasiado largas para guardarlas.",
        "Ces préférences sont trop longues pour être enregistrées.",
    ),
    "Enter the numbers of the selected movies.": (
        "Escribe los números de las películas seleccionadas.",
        "Saisissez les numéros des films sélectionnés.",
    ),
    "Enter movie numbers separated by commas.": (
        "Escribe números de película separados por comas.",
        "Saisissez des numéros de films séparés par des virgules.",
    ),
    "These movies do not exist: {names}.": (
        "Estas películas no existen: {names}.",
        "Ces films n’existent pas : {names}.",
    ),
    "Enter a whole number.": ("Escribe un número entero.", "Saisissez un nombre entier."),
    "invalid literal for int() with base {base}: {value}": (
        "Escribe un número entero en lugar de {value} (base {base}).",
        "Saisissez un nombre entier au lieu de {value} (base {base}).",
    ),
    "could not convert string to float: {value}": (
        "Escribe un número en lugar de {value}.",
        "Saisissez un nombre au lieu de {value}.",
    ),
    # Forms of the web pages.
    "Confirm removal before continuing.": (
        "Confirma la eliminación antes de continuar.",
        "Confirmez la suppression avant de continuer.",
    ),
    "Confirm that these values will be deleted.": (
        "Confirma que estos valores se eliminarán.",
        "Confirmez que ces valeurs seront supprimées.",
    ),
    "Confirm that you want to block this reader.": (
        "Confirma que quieres bloquear a este lector.",
        "Confirmez que vous voulez bloquer ce lecteur.",
    ),
    "This reader account is blocked already or does not exist.": (
        "Esta cuenta de lectura ya está bloqueada o no existe.",
        "Ce compte de lecture est déjà bloqué ou n’existe pas.",
    ),
    "These values changed after the form was opened. Open the page again and compare.": (
        "Estos valores cambiaron después de abrir el formulario. Abre la página de nuevo y "
        "compara.",
        "Ces valeurs ont changé après l’ouverture du formulaire. Rouvrez la page et comparez.",
    ),
    "The catalog changed after this page was opened. Open the page again and check it.": (
        "El catálogo cambió después de abrir esta página. Ábrela de nuevo y compruébalo.",
        "Le catalogue a changé après l’ouverture de cette page. Rouvrez-la et vérifiez.",
    ),
    "This list changed after the form was opened. Open it and try again.": (
        "Esta lista cambió después de abrir el formulario. Ábrela y vuelve a intentarlo.",
        "Cette liste a changé après l’ouverture du formulaire. Ouvrez-la et réessayez.",
    ),
    "This movie changed after the form was opened.": (
        "Esta película cambió después de abrir el formulario.",
        "Ce film a changé après l’ouverture du formulaire.",
    ),
    "This movie changed after the form was opened. Reload it and try again.": (
        "Esta película cambió después de abrir el formulario. Recárgala y vuelve a intentarlo.",
        "Ce film a changé après l’ouverture du formulaire. Rechargez-le et réessayez.",
    ),
    "A movie changed. Reopen Assign pictures and try again.": (
        "Una película cambió. Vuelve a abrir Asignar imágenes e inténtalo de nuevo.",
        "Un film a changé. Rouvrez Attribuer les images et réessayez.",
    ),
    "The definition changed. Reopen it before saving.": (
        "La definición cambió. Vuelve a abrirla antes de guardar.",
        "La définition a changé. Rouvrez-la avant d’enregistrer.",
    ),
    "The selection changed. Reload the catalog and try again.": (
        "La selección cambió. Recarga el catálogo y vuelve a intentarlo.",
        "La sélection a changé. Rechargez le catalogue et réessayez.",
    ),
    "Select one or more movies on the current page.": (
        "Selecciona una o más películas de la página actual.",
        "Sélectionnez un ou plusieurs films de la page actuelle.",
    ),
    "Choose a selection action.": (
        "Elige una acción para la selección.",
        "Choisissez une action pour la sélection.",
    ),
    "Choose a valid export scope.": (
        "Elige qué películas exportar.",
        "Choisissez les films à exporter.",
    ),
    "Choose a supported field and a non-empty replacement.": (
        "Elige un campo admitido y un valor nuevo que no esté vacío.",
        "Choisissez un champ pris en charge et une nouvelle valeur non vide.",
    ),
    "Choose distinct movies before assigning pictures.": (
        "Elige películas distintas antes de asignar imágenes.",
        "Choisissez des films différents avant d’attribuer des images.",
    ),
    "Choose between 1 and {count} distinct movies.": (
        "Elige entre 1 y {count} películas distintas.",
        "Choisissez entre 1 et {count} films différents.",
    ),
    "Choose between 1 and {count} distinct movie numbers.": (
        "Elige entre 1 y {count} números de película distintos.",
        "Choisissez entre 1 et {count} numéros de films différents.",
    ),
    "An upload does not match the selected movies.": (
        "Un archivo enviado no corresponde a las películas seleccionadas.",
        "Un fichier envoyé ne correspond pas aux films sélectionnés.",
    ),
    "Choose either a shared picture or individual pictures.": (
        "Elige una imagen común o imágenes por separado, no ambas.",
        "Choisissez une image commune ou des images séparées, pas les deux.",
    ),
    "Choose a custom-field action.": (
        "Elige una acción para los campos personalizados.",
        "Choisissez une action pour les champs personnalisés.",
    ),
    "Choose merge or dismiss.": (
        "Elige fusionar o descartar.",
        "Choisissez fusionner ou écarter.",
    ),
    "Choose one of the answers.": ("Elige una de las respuestas.", "Choisissez une des réponses."),
    "Question has changed. Check progress again.": (
        "La pregunta cambió. Vuelve a ver el progreso.",
        "La question a changé. Affichez à nouveau la progression.",
    ),
    "A preview is already running. Finish or cancel it first.": (
        "Ya hay una vista previa en curso. Termínala o cancélala primero.",
        "Un aperçu est déjà en cours. Terminez-le ou annulez-le d’abord.",
    ),
    "Catalog properties can hold up to 20,000 characters.": (
        "Las propiedades del catálogo admiten hasta 20 000 caracteres.",
        "Les propriétés du catalogue acceptent jusqu’à 20 000 caractères.",
    ),
    "IMDb lookup requires an OMDb API key.": (
        "La búsqueda en IMDb necesita una clave de OMDb.",
        "La recherche IMDb demande une clé OMDb.",
    ),
    "That extra cannot move in the selected direction.": (
        "Ese extra no se puede mover en esa dirección.",
        "Ce supplément ne peut pas être déplacé dans cette direction.",
    ),
    "Select at least one Extra.": (
        "Selecciona al menos un extra.",
        "Sélectionnez au moins un supplément.",
    ),
    "Enter the number of a movie in this catalog.": (
        "Escribe el número de una película de este catálogo.",
        "Saisissez le numéro d’un film de ce catalogue.",
    ),
    "Choose a field to change.": (
        "Elige un campo que cambiar.",
        "Choisissez un champ à modifier.",
    ),
    "Unknown preview operation.": (
        "Operación de vista previa desconocida.",
        "Opération d’aperçu inconnue.",
    ),
    "unsupported form encoding": (
        "El formulario usa una codificación no admitida",
        "Le formulaire utilise un encodage non pris en charge",
    ),
    "invalid form size": (
        "El formulario es demasiado grande o está vacío",
        "Le formulaire est trop grand ou vide",
    ),
    "incomplete form": ("El formulario llegó incompleto", "Le formulaire est arrivé incomplet"),
    "duplicate form value": (
        "Un valor del formulario está repetido",
        "Une valeur du formulaire est répétée",
    ),
    "form value is too large": (
        "Un valor del formulario es demasiado grande",
        "Une valeur du formulaire est trop grande",
    ),
    "invalid multipart upload": (
        "El archivo enviado no es válido",
        "Le fichier envoyé est incorrect",
    ),
    "invalid or duplicate upload field": (
        "Un campo del archivo enviado no es válido o se repite",
        "Un champ du fichier envoyé est incorrect ou répété",
    ),
    # Export checks.
    "{format} • {count} movies selected • {found} reopened in AMC Python": (
        "{format} • {count} película(s) seleccionada(s) • {found} leída(s) de nuevo en AMC Python",
        "{format} • {count} film(s) sélectionné(s) • {found} relu(s) dans AMC Python",
    ),
    "Review personal fields before sharing. Linked files and other applications were not checked.": (
        "Revisa los campos personales antes de compartir. No se comprobaron los archivos "
        "enlazados ni otros programas.",
        "Vérifiez les champs personnels avant de partager. Les fichiers liés et les autres "
        "programmes n’ont pas été vérifiés.",
    ),
    "Changed extras: {count}": ("Extras cambiados: {count}", "Suppléments modifiés : {count}"),
    "Changed or omitted metadata: {names}": (
        "Ajustes cambiados u omitidos: {names}",
        "Réglages modifiés ou omis : {names}",
    ),
    # Scripts.
    "Give the script a name.": ("Da un nombre al guion.", "Donnez un nom au script."),
    "The name can have {count} characters.": (
        "El nombre admite {count} caracteres.",
        "Le nom accepte {count} caractères.",
    ),
    "The name cannot contain {text}": (
        "El nombre no puede contener {text}",
        "Le nom ne peut pas contenir {text}",
    ),
    "The name cannot start or end with a dot or a space.": (
        "El nombre no puede empezar ni terminar con un punto o un espacio.",
        "Le nom ne peut pas commencer ni finir par un point ou une espace.",
    ),
    "Windows does not allow the name {name}.": (
        "Windows no admite el nombre {name}.",
        "Windows n’accepte pas le nom {name}.",
    ),
    "The script changed on disk. Reopen it before saving.": (
        "El guion cambió en el disco. Vuelve a abrirlo antes de guardar.",
        "Le script a changé sur le disque. Rouvrez-le avant d’enregistrer.",
    ),
    "The script changed on disk. Reopen it before saving or updating.": (
        "El guion cambió en el disco. Vuelve a abrirlo antes de guardar o actualizar.",
        "Le script a changé sur le disque. Rouvrez-le avant de l’enregistrer ou de le mettre à "
        "jour.",
    ),
    "Another {detail} is already named {name}.": (
        "Ya hay otro elemento ({detail}) con el nombre {name}.",
        "Un autre élément ({detail}) porte déjà le nom {name}.",
    ),
    "Give each {detail} a name.": (
        "Da un nombre a cada elemento ({detail}).",
        "Donnez un nom à chaque élément ({detail}).",
    ),
    "{label} cannot contain *), because that ends the script header.": (
        "{label} no puede contener *), porque eso termina la cabecera del guion.",
        "{label} ne peut pas contenir *), car cela termine l’en-tête du script.",
    ),
    "{label} must be one line of text.": (
        "{label} debe ser una línea de texto.",
        "{label} doit tenir sur une ligne.",
    ),
    "{label} must be a whole number.": (
        "{label} debe ser un número entero.",
        "{label} doit être un nombre entier.",
    ),
    "Use up to {count} different values for {name}.": (
        "Usa hasta {count} valores distintos para {name}.",
        "Utilisez jusqu’à {count} valeurs différentes pour {name}.",
    ),
    "The default of {name} must be one of its values.": (
        "El valor predeterminado de {name} debe ser uno de sus valores.",
        "La valeur par défaut de {name} doit être une de ses valeurs.",
    ),
    "Write each value of {name} as number=description.": (
        "Escribe cada valor de {name} como número=descripción.",
        "Saisissez chaque valeur de {name} sous la forme numéro=description.",
    ),
    "The comment at the start of this script does not end.": (
        "El comentario al comienzo de este guion no termina.",
        "Le commentaire au début de ce script n’est pas fermé.",
    ),
    "This script uses the Windows-1252 encoding, which has no '{text}'.": (
        "Este guion usa la codificación Windows-1252, que no tiene '{text}'.",
        "Ce script utilise l’encodage Windows-1252, qui n’a pas '{text}'.",
    ),
    "This change is not in the preview. Preview the script again.": (
        "Este cambio no está en la vista previa. Vuelve a la vista previa del guion.",
        "Cette modification n’est pas dans l’aperçu. Relancez l’aperçu du script.",
    ),
    "Choose at least one change to apply.": (
        "Elige al menos un cambio que aplicar.",
        "Choisissez au moins une modification à appliquer.",
    ),
    "Start the script preview again.": (
        "Inicia de nuevo la vista previa del guion.",
        "Relancez l’aperçu du script.",
    ),
    "The locks changed after this form was opened. Open it again.": (
        "La protección de campos cambió después de abrir el formulario. Ábrelo de nuevo.",
        "Les verrous ont changé après l’ouverture du formulaire. Rouvrez-le.",
    ),
    "This script has too many options for the form. Edit its source.": (
        "Este guion tiene demasiadas opciones para el formulario. Edita su código.",
        "Ce script a trop d’options pour le formulaire. Modifiez son code.",
    ),
    "The form does not match the preview. Preview the script again.": (
        "El formulario no corresponde a la vista previa. Vuelve a la vista previa del guion.",
        "Le formulaire ne correspond pas à l’aperçu. Relancez l’aperçu du script.",
    ),
    "Order must be a whole number.": (
        "El orden debe ser un número entero.",
        "L’ordre doit être un nombre entier.",
    ),
    "This form is incomplete. Reload it and try again.": (
        "Este formulario está incompleto. Recárgalo y vuelve a intentarlo.",
        "Ce formulaire est incomplet. Rechargez-le et réessayez.",
    ),
    "Select up to {count} movies for a script preview.": (
        "Selecciona hasta {count} películas para la vista previa de un guion.",
        "Sélectionnez au plus {count} films pour l’aperçu d’un script.",
    ),
    "Give each script file a different name.": (
        "Da un nombre distinto a cada archivo del guion.",
        "Donnez un nom différent à chaque fichier du script.",
    ),
    "Invalid script file name.": (
        "El nombre del archivo del guion no es válido.",
        "Le nom du fichier du script est incorrect.",
    ),
    "Script input was not selected for this run.": (
        "El archivo de entrada no se eligió para esta ejecución.",
        "Le fichier d’entrée n’a pas été choisi pour cette exécution.",
    ),
    "Script input exceeds the file size limit.": (
        "El archivo de entrada del guion es demasiado grande.",
        "Le fichier d’entrée du script est trop grand.",
    ),
    "Cannot create script folder.": (
        "No se puede crear la carpeta del guion.",
        "Impossible de créer le dossier du script.",
    ),
    "Script file aliases must be distinct.": (
        "Los alias de los archivos del guion deben ser distintos.",
        "Les alias des fichiers du script doivent être distincts.",
    ),
    "Script file allowance exceeds size or file count limits.": (
        "Los archivos autorizados para el guion superan el límite de tamaño o de cantidad.",
        "Les fichiers autorisés pour le script dépassent la limite de taille ou de nombre.",
    ),
    "Script folder conflicts with a file.": (
        "La carpeta del guion tiene el mismo nombre que un archivo.",
        "Le dossier du script porte le même nom qu’un fichier.",
    ),
    "Script folder limit reached.": (
        "Se ha alcanzado el límite de carpetas del guion.",
        "Le nombre maximal de dossiers du script est atteint.",
    ),
    "Script output folder does not exist.": (
        "La carpeta de salida del guion no existe.",
        "Le dossier de sortie du script n’existe pas.",
    ),
    "Script output was not approved for this run.": (
        "El archivo de salida no se autorizó para esta ejecución.",
        "Le fichier de sortie n’a pas été autorisé pour cette exécution.",
    ),
    "Script output exceeds the file size limit.": (
        "El archivo de salida del guion es demasiado grande.",
        "Le fichier de sortie du script est trop grand.",
    ),
    "Scripts cannot move or rename your original files.": (
        "Los guiones no pueden mover ni renombrar tus archivos originales.",
        "Les scripts ne peuvent pas déplacer ni renommer vos fichiers d’origine.",
    ),
    "Choose a new ZIP file for the script export.": (
        "Elige un archivo ZIP nuevo para la exportación del guion.",
        "Choisissez un nouveau fichier ZIP pour l’exportation du script.",
    ),
    "script is not permitted to modify field '{name}'": (
        "El guion no puede cambiar el campo '{name}'",
        "Le script ne peut pas modifier le champ '{name}'",
    ),
    "script is not permitted to modify the movie picture": (
        "El guion no puede cambiar la imagen de la película",
        "Le script ne peut pas modifier l’image du film",
    ),
    "script is not permitted to modify extras": (
        "El guion no puede cambiar los extras",
        "Le script ne peut pas modifier les suppléments",
    ),
    "script is not permitted to add extras": (
        "El guion no puede añadir extras",
        "Le script ne peut pas ajouter de suppléments",
    ),
    "script is not permitted to delete extras": (
        "El guion no puede eliminar extras",
        "Le script ne peut pas supprimer de suppléments",
    ),
    "This older version is no longer available.": (
        "Esta versión anterior ya no está disponible.",
        "Cette version antérieure n’est plus disponible.",
    ),
    "The script already has the content of this version.": (
        "El guion ya tiene el contenido de esta versión.",
        "Le script a déjà le contenu de cette version.",
    ),
    "Another script update is running. Try again later.": (
        "Hay otra actualización de guiones en curso. Vuelve a intentarlo más tarde.",
        "Une autre mise à jour de script est en cours. Réessayez plus tard.",
    ),
    "{name} changed on disk. Review the update again.": (
        "{name} cambió en el disco. Revisa la actualización de nuevo.",
        "{name} a changé sur le disque. Vérifiez à nouveau la mise à jour.",
    ),
    "The publisher did not send a script file for {name}.": (
        "El editor no envió un archivo de guion para {name}.",
        "L’éditeur n’a pas envoyé de fichier de script pour {name}.",
    ),
    "The publisher sent an empty file for {name}.": (
        "El editor envió un archivo vacío para {name}.",
        "L’éditeur a envoyé un fichier vide pour {name}.",
    ),
    "Choose what to do with the unit {name}.": (
        "Elige qué hacer con la unidad {name}.",
        "Choisissez quoi faire de l’unité {name}.",
    ),
    # Online services.
    "an OMDb API key is required": (
        "Se necesita una clave de OMDb",
        "Une clé OMDb est nécessaire",
    ),
    "either imdb_id or title is required": (
        "Se necesita un número de IMDb o un título",
        "Un numéro IMDb ou un titre est nécessaire",
    ),
    "OMDb returned invalid JSON: {error}": (
        "OMDb envió datos no válidos: {error}",
        "OMDb a envoyé des données incorrectes : {error}",
    ),
    "OMDb response was not a JSON object": (
        "OMDb envió datos no válidos",
        "OMDb a envoyé des données incorrectes",
    ),
    "Do not put the proxy password in the address. Set {name}.": (
        "No pongas la contraseña del proxy en la dirección. Usa {name}.",
        "Ne mettez pas le mot de passe du proxy dans l’adresse. Utilisez {name}.",
    ),
    "GitHub returned invalid release information.": (
        "GitHub envió datos de versión no válidos.",
        "GitHub a envoyé des informations de version incorrectes.",
    ),
    "Choose a separate .workspace file": (
        "Elige otro archivo .workspace",
        "Choisissez un autre fichier .workspace",
    ),
    "Choose an AMC workspace": (
        "Elige un espacio de trabajo de AMC",
        "Choisissez un espace de travail AMC",
    ),
    "Choose a separate .cleanup file": (
        "Elige otro archivo .cleanup",
        "Choisissez un autre fichier .cleanup",
    ),
    "Changed {label}: {count}": (
        "Cambios en {label}: {count}",
        "Modifications de {label} : {count}",
    ),
    "Omitted {label}: {count}": (
        "Omisiones en {label}: {count}",
        "Omissions de {label} : {count}",
    ),
    "Converted title: {count}": ("Títulos convertidos: {count}", "Titres convertis : {count}"),
    "Unexpected movie number: {count}": (
        "Números de película inesperados: {count}",
        "Numéros de films inattendus : {count}",
    ),
    "Partial export. Catalog-wide history and private metadata may be excluded.": (
        "Exportación parcial. Puede faltar el historial general y los datos privados del catálogo.",
        "Exportation partielle. L’historique général et les données privées du catalogue peuvent "
        "manquer.",
    ),
    "No differences detected in populated fields or source metadata.": (
        "No se detectaron diferencias en los campos rellenados ni en los ajustes.",
        "Aucune différence détectée dans les champs remplis ni dans les réglages.",
    ),
    "Pictures: {message}": ("Imágenes: {message}", "Images : {message}"),
    "To change: {count}  ·  Left as they are: {rest}": (
        "Se cambiarán: {count}  ·  Sin cambios: {rest}",
        "À modifier : {count}  ·  Laissées telles quelles : {rest}",
    ),
    "Changed: {count}  ·  Left as they are: {rest}": (
        "Cambiadas: {count}  ·  Sin cambios: {rest}",
        "Modifiées : {count}  ·  Laissées telles quelles : {rest}",
    ),
    "To change: {count}  ·  Left as they are: {rest}  ·  Skipped with a problem: {skipped}": (
        "Se cambiarán: {count}  ·  Sin cambios: {rest}  ·  Omitidas por un problema: {skipped}",
        "À modifier : {count}  ·  Laissées telles quelles : {rest}  ·  Ignorées à cause d’un "
        "problème : {skipped}",
    ),
    "Changed: {count}  ·  Left as they are: {rest}  ·  Skipped with a problem: {skipped}": (
        "Cambiadas: {count}  ·  Sin cambios: {rest}  ·  Omitidas por un problema: {skipped}",
        "Modifiées : {count}  ·  Laissées telles quelles : {rest}  ·  Ignorées à cause d’un "
        "problème : {skipped}",
    ),
    "… {count} more": ("… {count} más", "… {count} de plus"),
    # Jellyfin, scripts and moving from the original program.
    "Import exceeds {size} MiB": (
        "La importación supera los {size} MiB",
        "L’importation dépasse {size} Mio",
    ),
    "Choose DVD Profiler XML, a GCstar movie file or a Kodi movie NFO.": (
        "Elige un XML de DVD Profiler, un archivo de películas de GCstar o un NFO de Kodi.",
        "Choisissez un XML de DVD Profiler, un fichier de films GCstar ou un NFO de Kodi.",
    ),
    "Jellyfin collection exceeds 100,000 movies": (
        "La colección de Jellyfin supera las 100 000 películas",
        "La collection Jellyfin dépasse 100 000 films",
    ),
    "Choose an HTTPS server without credentials and supply a Jellyfin token.": (
        "Elige un servidor HTTPS sin credenciales en la dirección y escribe una clave de Jellyfin.",
        "Choisissez un serveur HTTPS sans identifiants dans l’adresse et saisissez une clé "
        "Jellyfin.",
    ),
    "Jellyfin page exceeds {size} MiB": (
        "Una respuesta de Jellyfin supera los {size} MiB",
        "Une réponse de Jellyfin dépasse {size} Mio",
    ),
    "Incomplete Jellyfin result": (
        "El resultado de Jellyfin está incompleto",
        "Le résultat de Jellyfin est incomplet",
    ),
    "The address of the server is not valid.": (
        "La dirección del servidor no es válida.",
        "L’adresse du serveur est incorrecte.",
    ),
    "The answer of the server was cut off.": (
        "La respuesta del servidor se cortó.",
        "La réponse du serveur a été coupée.",
    ),
    "The certificate of the server is not trusted, so the key was not sent: {error}": (
        "El certificado del servidor no es de confianza, así que no se envió la clave: {error}",
        "Le certificat du serveur n’est pas fiable, la clé n’a donc pas été envoyée : {error}",
    ),
    "Invalid Jellyfin response: the answer was cut off.": (
        "La respuesta de Jellyfin no es válida: se cortó.",
        "La réponse de Jellyfin est incorrecte : elle a été coupée.",
    ),
    "The server could not be reached: {error}": (
        "No se pudo conectar con el servidor: {error}",
        "Impossible de joindre le serveur : {error}",
    ),
    "Invalid Jellyfin movie list": (
        "La lista de películas de Jellyfin no es válida",
        "La liste de films de Jellyfin est incorrecte",
    ),
    "Invalid Jellyfin response: the answer is incomplete or not from Jellyfin.": (
        "La respuesta no es válida: está incompleta o no es de Jellyfin.",
        "La réponse est incorrecte : elle est incomplète ou ne vient pas de Jellyfin.",
    ),
    "Invalid Jellyfin response": (
        "La respuesta de Jellyfin no es válida",
        "La réponse de Jellyfin est incorrecte",
    ),
    "The server took too long to answer.": (
        "El servidor tardó demasiado en responder.",
        "Le serveur a mis trop de temps à répondre.",
    ),
    "Invalid or repeated Jellyfin ID. Try again.": (
        "Un número de Jellyfin no es válido o se repite. Vuelve a intentarlo.",
        "Un identifiant Jellyfin est incorrect ou répété. Réessayez.",
    ),
    "Settings file is too large.": (
        "El archivo de ajustes es demasiado grande.",
        "Le fichier de réglages est trop grand.",
    ),
    "No compatible AMC display settings found.": (
        "No se encontraron ajustes de AMC compatibles.",
        "Aucun réglage d’AMC compatible n’a été trouvé.",
    ),
    "Choose an AMC, XML, JSON or CSV catalog.": (
        "Elige un catálogo AMC, XML, JSON o CSV.",
        "Choisissez un catalogue AMC, XML, JSON ou CSV.",
    ),
    "Resolve picture problems before migration.": (
        "Resuelve los problemas de las imágenes antes de la migración.",
        "Corrigez les problèmes d’images avant la migration.",
    ),
    "Invalid AMC preferences.": (
        "Las preferencias de AMC no son válidas.",
        "Les préférences d’AMC sont incorrectes.",
    ),
    "Missing linked image: {name}": (
        "Falta una imagen enlazada: {name}",
        "Image liée manquante : {name}",
    ),
    "Choose the original AMC data folder.": (
        "Elige la carpeta de datos del AMC original.",
        "Choisissez le dossier de données de l’AMC d’origine.",
    ),
    "Source files changed. Preview the migration again.": (
        "Los archivos de origen cambiaron. Vuelve a la vista previa de la migración.",
        "Les fichiers sources ont changé. Relancez l’aperçu de la migration.",
    ),
    "Choose a new folder. Existing folders are never merged.": (
        "Elige una carpeta nueva. Las carpetas existentes nunca se fusionan.",
        "Choisissez un nouveau dossier. Les dossiers existants ne sont jamais fusionnés.",
    ),
    "The script did not stage any files.": (
        "El guion no preparó ningún archivo.",
        "Le script n’a préparé aucun fichier.",
    ),
    "Duplicate script input or too many input files.": (
        "Hay archivos de entrada repetidos o demasiados.",
        "Des fichiers d’entrée sont en double ou trop nombreux.",
    ),
    "Script export filenames must be portable and distinct.": (
        "Los nombres de los archivos exportados deben ser portátiles y distintos.",
        "Les noms des fichiers exportés doivent être portables et différents.",
    ),
    "The {detail} name '{name}' cannot contain = or |, or start with [.": (
        "El nombre '{name}' ({detail}) no puede contener = ni |, ni empezar por [.",
        "Le nom '{name}' ({detail}) ne peut pas contenir = ou |, ni commencer par [.",
    ),
    "The default of {name} cannot contain |.": (
        "El valor predeterminado de {name} no puede contener |.",
        "La valeur par défaut de {name} ne peut pas contenir |.",
    ),
    "The descriptions of {name} cannot contain |.": (
        "Las descripciones de {name} no pueden contener |.",
        "Les descriptions de {name} ne peuvent pas contenir |.",
    ),
    "These properties cannot be written to the script header.": (
        "Estas propiedades no se pueden escribir en la cabecera del guion.",
        "Ces propriétés ne peuvent pas être écrites dans l’en-tête du script.",
    ),
    "The scripts folder has more than one unit with the name {name}.": (
        "La carpeta de guiones tiene más de una unidad con el nombre {name}.",
        "Le dossier des scripts contient plusieurs unités portant le nom {name}.",
    ),
    "This unit is not part of the update: {name}": (
        "Esta unidad no forma parte de la actualización: {name}",
        "Cette unité ne fait pas partie de la mise à jour : {name}",
    ),
    "The new shared units would stop these scripts: {names}. Use the new copies only for this "
    "script.": (
        "Las unidades compartidas nuevas impedirían usar estos guiones: {names}. Usa las copias "
        "nuevas solo para este guion.",
        "Les nouvelles unités partagées bloqueraient ces scripts : {names}. Utilisez les "
        "nouvelles copies seulement pour ce script.",
    ),
    "The older units would stop {name}: {error}": (
        "Las unidades antiguas impedirían usar {name}: {error}",
        "Les anciennes unités bloqueraient {name} : {error}",
    ),
    "This file name cannot be part of a script update: {name}": (
        "Este nombre de archivo no puede formar parte de una actualización: {name}",
        "Ce nom de fichier ne peut pas faire partie d’une mise à jour : {name}",
    ),
    "A script update does not follow links: {name}": (
        "Una actualización de guiones no sigue enlaces: {name}",
        "Une mise à jour de script ne suit pas les liens : {name}",
    ),
    "An older script version cannot be read: {error}": (
        "No se puede leer una versión anterior del guion: {error}",
        "Une version antérieure du script est illisible : {error}",
    ),
    "The interrupted script update cannot be read: {error}": (
        "No se puede leer la actualización interrumpida del guion: {error}",
        "La mise à jour interrompue du script est illisible : {error}",
    ),
    "Invalid script filename.": (
        "El nombre de archivo del guion no es válido.",
        "Le nom de fichier du script est incorrect.",
    ),
    "script web request destination is not allowed": (
        "El guion no puede conectarse a esa dirección",
        "Le script ne peut pas se connecter à cette adresse",
    ),
    "script web request limit reached": (
        "El guion hizo demasiadas peticiones",
        "Le script a fait trop de requêtes",
    ),
    "script web response exceeds size limit": (
        "La respuesta para el guion es demasiado grande",
        "La réponse pour le script est trop grande",
    ),
    "script web request returned HTTP {code}": (
        "El sitio respondió con el código HTTP {code}",
        "Le site a répondu avec le code HTTP {code}",
    ),
    "script web response took too long": (
        "El sitio tardó demasiado en responder",
        "Le site a mis trop de temps à répondre",
    ),
    "script regular expression time limit reached": (
        "Una expresión regular del guion tardó demasiado",
        "Une expression régulière du script a pris trop de temps",
    ),
    "The file with search addresses is too large.": (
        "El archivo de direcciones de búsqueda es demasiado grande.",
        "Le fichier des adresses de recherche est trop grand.",
    ),
    "The file has no list of search addresses.": (
        "El archivo no tiene una lista de direcciones de búsqueda.",
        "Le fichier ne contient pas de liste d’adresses de recherche.",
    ),
    "cannot identify catalog format: {name}": (
        "No se reconoce el formato del catálogo: {name}",
        "Le format du catalogue n’est pas reconnu : {name}",
    ),
    # Synchronizing two copies.
    "This picture file appeared during the sync: {name}": (
        "Este archivo de imagen apareció durante la sincronización: {name}",
        "Ce fichier image est apparu pendant la synchronisation : {name}",
    ),
    "Save the catalog first.": (
        "Guarda primero el catálogo.",
        "Enregistrez d’abord le catalogue.",
    ),
    "Save this catalog as a new AMC or JSON file first.": (
        "Guarda primero este catálogo en un archivo AMC o JSON nuevo.",
        "Enregistrez d’abord ce catalogue dans un nouveau fichier AMC ou JSON.",
    ),
    "Choose a different file for each copy.": (
        "Elige un archivo distinto para cada copia.",
        "Choisissez un fichier différent pour chaque copie.",
    ),
    "{name} cannot keep some of these values. Use JSON copies.": (
        "{name} no puede conservar algunos de estos valores. Usa copias JSON.",
        "{name} ne peut pas garder certaines de ces valeurs. Utilisez des copies JSON.",
    ),
    "Choose fields to synchronize.": (
        "Elige los campos que sincronizar.",
        "Choisissez les champs à synchroniser.",
    ),
    "Choose a new file, or the common copy of this sync.": (
        "Elige un archivo nuevo o la copia común de esta sincronización.",
        "Choisissez un nouveau fichier ou la copie commune de cette synchronisation.",
    ),
    "Save the common copy as an AMC or JSON file.": (
        "Guarda la copia común como archivo AMC o JSON.",
        "Enregistrez la copie commune en fichier AMC ou JSON.",
    ),
    "Save this common copy as a JSON file.": (
        "Guarda esta copia común como archivo JSON.",
        "Enregistrez cette copie commune en fichier JSON.",
    ),
    "Choose a .json file for the common copy instead.": (
        "Elige mejor un archivo .json para la copia común.",
        "Choisissez plutôt un fichier .json pour la copie commune.",
    ),
    "There is no finished sync to undo.": (
        "No hay ninguna sincronización terminada que deshacer.",
        "Il n’y a pas de synchronisation terminée à annuler.",
    ),
    "Save the copies as AMC or JSON files.": (
        "Guarda las copias como archivos AMC o JSON.",
        "Enregistrez les copies en fichiers AMC ou JSON.",
    ),
    "This file already exists: {name}": (
        "Este archivo ya existe: {name}",
        "Ce fichier existe déjà : {name}",
    ),
    "{name} was changed after the sync, so it stays as it is. The catalog from before the sync "
    "is {backup}": (
        "{name} cambió después de la sincronización, así que se queda como está. El catálogo "
        "anterior a la sincronización es {backup}",
        "{name} a changé après la synchronisation et reste donc tel quel. Le catalogue d’avant "
        "la synchronisation est {backup}",
    ),
    "Select an existing synchronization row.": (
        "Selecciona una fila de sincronización existente.",
        "Sélectionnez une ligne de synchronisation existante.",
    ),
    "Catalog changed. Compare again. {name}": (
        "El catálogo cambió. Vuelve a comparar. {name}",
        "Le catalogue a changé. Comparez à nouveau. {name}",
    ),
    # Other checks.
    "Unsupported installed version.": (
        "La versión instalada no se reconoce.",
        "La version installée n’est pas reconnue.",
    ),
    "GitHub returned an unusually large release response.": (
        "GitHub envió una respuesta demasiado grande.",
        "GitHub a envoyé une réponse trop grande.",
    ),
    "GitHub returned an unsupported release tag.": (
        "GitHub envió un número de versión que no se reconoce.",
        "GitHub a envoyé un numéro de version non reconnu.",
    ),
    "the editor secret cannot be empty": (
        "La clave del editor no puede estar vacía",
        "La clé de l’éditeur ne peut pas être vide",
    ),
    "invalid export query": (
        "La petición de exportación no es válida",
        "La demande d’exportation est incorrecte",
    ),
    "invalid upload payload": (
        "El archivo enviado no es válido",
        "Le fichier envoyé est incorrect",
    ),
    "The policy add needs the file of the catalog.": (
        "Para añadir los ajustes se necesita el archivo del catálogo.",
        "Pour ajouter les réglages, il faut le fichier du catalogue.",
    ),
    "Resolve duplicate or incomplete definitions before editing.": (
        "Corrige las definiciones repetidas o incompletas antes de editar.",
        "Corrigez les définitions en double ou incomplètes avant de les modifier.",
    ),
    "Movie {number} has misaligned values.": (
        "Los valores de la película {number} no encajan con los campos.",
        "Les valeurs du film {number} ne correspondent pas aux champs.",
    ),
    "Movie {number} has ambiguous values.": (
        "La película {number} tiene valores ambiguos.",
        "Le film {number} a des valeurs ambiguës.",
    ),
    "HTML output path collision: {name} and {other}": (
        "Dos páginas HTML tendrían el mismo archivo: {name} y {other}",
        "Deux pages HTML auraient le même fichier : {name} et {other}",
    ),
    "picture path collides with HTML output: {name}": (
        "Una imagen tendría el mismo archivo que una página HTML: {name}",
        "Une image aurait le même fichier qu’une page HTML : {name}",
    ),
    "picture filename collision: {name}": (
        "Dos imágenes tendrían el mismo nombre: {name}",
        "Deux images auraient le même nom : {name}",
    ),
    "Use up to 64 separate Extra loops with matching end markers.": (
        "Usa hasta 64 listas de extras separadas con sus marcas de fin.",
        "Utilisez au plus 64 listes de suppléments séparées avec leurs marques de fin.",
    ),
    "Expected category, checked, first and last in Extra loop.": (
        "Una lista de extras necesita categoría, marca, primero y último.",
        "Une liste de suppléments demande catégorie, coche, premier et dernier.",
    ),
    "The first and last Extra must be whole numbers.": (
        "El primer y el último extra deben ser números enteros.",
        "Le premier et le dernier supplément doivent être des nombres entiers.",
    ),
    "Printable layout exceeds 32 MiB.": (
        "El diseño para imprimir supera los 32 MiB.",
        "La disposition à imprimer dépasse 32 Mio.",
    ),
    "invalid non-finite JSON number: {value}": (
        "El archivo JSON tiene un número no válido: {value}",
        "Le fichier JSON contient un nombre incorrect : {value}",
    ),
    "Unknown Extra fields: {names}": (
        "Campos de extras desconocidos: {names}",
        "Champs de suppléments inconnus : {names}",
    ),
    "Choose a change after persistent IDs were enabled.": (
        "Elige un cambio posterior a la activación de los identificadores.",
        "Choisissez une modification postérieure à l’activation des identifiants.",
    ),
    "GitHub returned HTTP {code}. Try again later.": (
        "GitHub respondió con el código HTTP {code}. Vuelve a intentarlo más tarde.",
        "GitHub a répondu avec le code HTTP {code}. Réessayez plus tard.",
    ),
    "Could not verify GitHub's HTTPS certificate.": (
        "No se pudo comprobar el certificado HTTPS de GitHub.",
        "Impossible de vérifier le certificat HTTPS de GitHub.",
    ),
    "The connection to GitHub timed out.": (
        "La conexión con GitHub tardó demasiado.",
        "La connexion à GitHub a pris trop de temps.",
    ),
    "Could not connect to GitHub to check for updates.": (
        "No se pudo conectar con GitHub para buscar actualizaciones.",
        "Impossible de se connecter à GitHub pour chercher des mises à jour.",
    ),
    "script execution limit reached": (
        "El guion tardó demasiado y se detuvo",
        "Le script a pris trop de temps et a été arrêté",
    ),
    "Scripts cannot launch programs.": (
        "Los guiones no pueden iniciar programas.",
        "Les scripts ne peuvent pas lancer de programmes.",
    ),
    "The script stopped with an error.": (
        "El guion se detuvo con un error.",
        "Le script s’est arrêté avec une erreur.",
    ),
    "The script used a value of the wrong type.": (
        "El guion usó un valor del tipo equivocado.",
        "Le script a utilisé une valeur du mauvais type.",
    ),
    "unsupported AMC script operation: {name}": (
        "El guion usa una función que AMC Python no tiene: {name}",
        "Le script utilise une fonction absente d’AMC Python : {name}",
    ),
    "unsupported script syntax on line {number}": (
        "No se entiende la línea {number} del guion",
        "La ligne {number} du script n’est pas comprise",
    ),
    "unexpected end of script": (
        "El guion termina antes de tiempo",
        "Le script se termine trop tôt",
    ),
    "unknown script variable '{name}'": (
        "Variable de guion desconocida: '{name}'",
        "Variable de script inconnue : '{name}'",
    ),
    "no recorded script response for {name} request": (
        "No hay una respuesta grabada para la petición {name} del guion",
        "Aucune réponse enregistrée pour la requête {name} du script",
    ),
    "AMC shared unit missing or ambiguous: {name}": (
        "Falta una unidad compartida o hay varias: {name}",
        "Une unité partagée manque ou existe en plusieurs exemplaires : {name}",
    ),
    "script division by zero": ("El guion divide por cero", "Le script divise par zéro"),
    "script source exceeds size limit": (
        "El guion es demasiado grande",
        "Le script est trop grand",
    ),
    "movie {number} does not exist": (
        "La película {number} no existe",
        "Le film {number} n’existe pas",
    ),
    "borrower does not exist: {name}": (
        "El prestatario no existe: {name}",
        "L’emprunteur n’existe pas : {name}",
    ),
    "Cancelled": ("Cancelado", "Annulé"),
    "Extra loop exceeds 32 MiB.": (
        "Una lista de extras supera los 32 MiB.",
        "Une liste de suppléments dépasse 32 Mio.",
    ),
    "catalog exceeds file-size limit: {size} > {limit}": (
        "El catálogo es demasiado grande: {size} > {limit}",
        "Le catalogue est trop grand : {size} > {limit}",
    ),
    "{name} is an older AMC file and is read-only. Save a copy first.": (
        "{name} es un archivo AMC antiguo de solo lectura. Guarda antes una copia.",
        "{name} est un ancien fichier AMC en lecture seule. Enregistrez d’abord une copie.",
    ),
    "{count} rows cannot use the choice '{label}'.": (
        "{count} fila(s) no admiten la opción '{label}'.",
        "{count} ligne(s) n’acceptent pas le choix '{label}'.",
    ),
    "A movie is already in a manual pair.": (
        "Una película ya está en una pareja manual.",
        "Un film est déjà dans une paire manuelle.",
    ),
    "Manual pairing cannot override a known movie identity.": (
        "Una pareja manual no puede cambiar una película ya identificada.",
        "Une paire manuelle ne peut pas remplacer un film déjà identifié.",
    ),
    "Movie {number} has no difference with this choice.": (
        "La película {number} no tiene diferencias con esta opción.",
        "Le film {number} n’a pas de différence avec ce choix.",
    ),
    "Movie {number} is not in {name}.": (
        "La película {number} no está en {name}.",
        "Le film {number} n’est pas dans {name}.",
    ),
    "No shared IDs. Check the common base or review matches manually.": (
        "No hay identificadores comunes. Comprueba la copia común o revisa las coincidencias a "
        "mano.",
        "Aucun identifiant commun. Vérifiez la copie commune ou examinez les correspondances à "
        "la main.",
    ),
    "These movies already match by persistent ID.": (
        "Estas películas ya coinciden por su ID persistente.",
        "Ces films correspondent déjà par leur ID persistant.",
    ),
    "This movie is not in a manual pair.": (
        "Esta película no está en una pareja manual.",
        "Ce film n’est pas dans une paire manuelle.",
    ),
    "Use saved copies with persistent IDs enabled before branching. Prepare the copies for sync "
    "first.": (
        "Usa copias guardadas con identificadores activados antes de separarlas. Prepara primero "
        "las copias para la sincronización.",
        "Utilisez des copies enregistrées dont les identifiants ont été activés avant la "
        "séparation. Préparez d’abord les copies pour la synchronisation.",
    ),
    "This expression takes too long: {text}": (
        "Esta expresión tarda demasiado: {text}",
        "Cette expression prend trop de temps : {text}",
    ),
    "Choose how to keep the pictures of the script.": (
        "Elige cómo conservar las imágenes del guion.",
        "Choisissez comment garder les images du script.",
    ),
    "Could not save {name}. {reason} ({detail})": (
        "No se pudo guardar {name}. {reason} ({detail})",
        "Impossible d’enregistrer {name}. {reason} ({detail})",
    ),
    "Could not save {name}. {reason} ({detail}) {problem}": (
        "No se pudo guardar {name}. {reason} ({detail}) {problem}",
        "Impossible d’enregistrer {name}. {reason} ({detail}) {problem}",
    ),
    "The file or its folder is read-only, or another program uses it.": (
        "El archivo o su carpeta son de solo lectura, o los usa otro programa.",
        "Le fichier ou son dossier est en lecture seule, ou un autre programme l’utilise.",
    ),
    "The folder is not there. A drive may be disconnected.": (
        "La carpeta no está. Puede que haya una unidad desconectada.",
        "Le dossier n’est pas là. Un lecteur est peut-être déconnecté.",
    ),
    "The system reported a problem.": (
        "El sistema indicó un problema.",
        "Le système a signalé un problème.",
    ),
    "No backup was made.": (
        "No se hizo ninguna copia de seguridad.",
        "Aucune sauvegarde n’a été faite.",
    ),
    "Nothing was restored.": ("No se restauró nada.", "Rien n’a été restauré."),
    "The last saved file is unchanged.": (
        "El último archivo guardado no ha cambiado.",
        "Le dernier fichier enregistré n’a pas changé.",
    ),
    "The file may already have the new version. Reload it to see.": (
        "Puede que el archivo ya tenga la versión nueva. Recárgalo para verlo.",
        "Le fichier contient peut-être déjà la nouvelle version. Rechargez-le pour le voir.",
    ),
    "Movie {number} has several different values with this name. A field can hold only one, so "
    "nothing was changed.": (
        "La película {number} tiene varios valores distintos con este nombre. Un campo solo "
        "puede tener uno, así que no se cambió nada.",
        "Le film {number} a plusieurs valeurs différentes portant ce nom. Un champ ne peut en "
        "contenir qu’une, donc rien n’a été modifié.",
    ),
    "Movie {number} has a value that does not fit this type. Choose String.": (
        "La película {number} tiene un valor que no se ajusta a este tipo. Elige «Texto corto».",
        "Le film {number} a une valeur qui ne convient pas à ce type. Choisissez « Texte court ».",
    ),
    "Enter a thumbnail size from {low} to {high}.": (
        "Escribe un tamaño de miniatura de {low} a {high}.",
        "Saisissez une taille de miniature de {low} à {high}.",
    ),
    "A template needs 1 to {limit} characters.": (
        "Una plantilla necesita de 1 a {limit} caracteres.",
        "Un modèle doit avoir de 1 à {limit} caractères.",
    ),
    "Enter a template name of up to {limit} characters.": (
        "Escribe un nombre de plantilla de hasta {limit} caracteres.",
        "Saisissez un nom de modèle de {limit} caractères au plus.",
    ),
    "The server keeps up to {limit} templates. Delete one first.": (
        "El servidor guarda hasta {limit} plantillas. Elimina una primero.",
        "Le serveur garde jusqu’à {limit} modèles. Supprimez-en un d’abord.",
    ),
    "{label} must be 10 or less.": (
        "{label} debe ser 10 o menos.",
        "{label} doit être de 10 ou moins.",
    ),
    "a pattern cannot call itself": (
        "un patrón no puede llamarse a sí mismo",
        "un motif ne peut pas s’appeler lui-même",
    ),
    # Catalog management, synchronization and templates.
    "Choose a picture in an allowed picture folder.": (
        "Elige una imagen de una carpeta de imágenes permitida.",
        "Choisissez une image dans un dossier d’images autorisé.",
    ),
    "Choose a supported field.": (
        "Elige un campo compatible.",
        "Choisissez un champ pris en charge.",
    ),
    "Choose a valid color tag.": (
        "Elige una etiqueta de color válida.",
        "Choisissez une étiquette de couleur valide.",
    ),
    "Choose either a file or a replacement path.": (
        "Elige un archivo o indica una ruta de sustitución, pero no ambos.",
        "Choisissez un fichier ou indiquez un chemin de remplacement, mais pas les deux.",
    ),
    "Color tag must be a number.": (
        "La etiqueta de color debe ser un número.",
        "L’étiquette de couleur doit être un nombre.",
    ),
    "Compare the catalogs again.": (
        "Vuelve a comparar los catálogos.",
        "Comparez à nouveau les catalogues.",
    ),
    "Container editing requires private access and a container listener.": (
        "Para editar en un contenedor, activa el acceso privado y la escucha en el contenedor.",
        "Pour modifier le catalogue dans un conteneur, activez l’accès privé et l’écoute dans le conteneur.",
    ),
    "Destination must end with .zip": (
        "El nombre del archivo de destino debe terminar en .zip",
        "Le nom du fichier de destination doit se terminer par .zip",
    ),
    "Enter a destination ZIP path.": (
        "Indica la ruta de destino del archivo ZIP.",
        "Indiquez le chemin de destination du fichier ZIP.",
    ),
    "Enter a non-empty replacement (max 1024 chars).": (
        "Escribe un texto de sustitución de 1 a 1024 caracteres.",
        "Saisissez un texte de remplacement de 1 à 1 024 caractères.",
    ),
    "Enter a path for the common copy.": (
        "Indica la ruta de la copia común.",
        "Indiquez le chemin de la copie commune.",
    ),
    "Enter a template folder path.": (
        "Indica la ruta de la carpeta de plantillas.",
        "Indiquez le chemin du dossier des modèles.",
    ),
    "Enter an output folder path.": (
        "Indica la ruta de la carpeta de salida.",
        "Indiquez le chemin du dossier de sortie.",
    ),
    "Enter paths for both the other copy and the common copy.": (
        "Indica las rutas de la otra copia y de la copia común.",
        "Indiquez les chemins de l’autre copie et de la copie commune.",
    ),
    "Invalid movie number.": ("Número de película no válido.", "Numéro de film non valide."),
    "No full.html or individual.html found in that folder.": (
        "No se encontró ni full.html ni individual.html en esa carpeta.",
        "Ce dossier ne contient ni full.html ni individual.html.",
    ),
    "No valid movies selected.": (
        "No se ha seleccionado ninguna película válida.",
        "Aucun film valide n’est sélectionné.",
    ),
    "Provide only the HTTPS origin, without credentials or a path": (
        "Indica solo el origen HTTPS, sin credenciales ni ruta",
        "Indiquez uniquement l’origine HTTPS, sans identifiants ni chemin",
    ),
    "Template folder not found: {folder}": (
        "No se encontró la carpeta de plantillas: {folder}",
        "Dossier des modèles introuvable : {folder}",
    ),
    "This picture link no longer needs repair.": (
        "Ya no hace falta reparar el enlace de esta imagen.",
        "Le lien vers cette image n’a plus besoin d’être réparé.",
    ),
    "Too many movies selected.": (
        "Hay demasiadas películas seleccionadas.",
        "Trop de films sont sélectionnés.",
    ),
    "Too many query fields.": (
        "La consulta tiene demasiados campos.",
        "La requête contient trop de champs.",
    ),
    "Unknown action.": ("Acción desconocida.", "Action inconnue."),
    "Choose a template with movie fields.": (
        "Elige una plantilla con campos de película.",
        "Choisissez un modèle contenant des champs de film.",
    ),
    "Invalid HTML declaration.": ("Declaración HTML no válida.", "Déclaration HTML non valide."),
    "Template file is too large.": (
        "El archivo de plantilla es demasiado grande.",
        "Le fichier du modèle est trop volumineux.",
    ),
    "Invalid collection details": (
        "Datos de colección no válidos",
        "Informations sur la collection non valides",
    ),
    "Unknown activity": ("Actividad desconocida", "Activité inconnue"),
    "Unknown report": ("Informe desconocido", "Rapport inconnu"),
    "Choose a nonempty AMC or JSON catalog.": (
        "Elige un catálogo AMC o JSON que no esté vacío.",
        "Choisissez un catalogue AMC ou JSON non vide.",
    ),
    "Choose both the other working copy and the common copy.": (
        "Elige tanto la otra copia de trabajo como la copia común.",
        "Choisissez à la fois l’autre copie de travail et la copie commune.",
    ),
    "Too many changes for a web form. Use the desktop sync tool.": (
        "Hay demasiados cambios para un formulario web. Usa la herramienta de sincronización de la aplicación de escritorio.",
        "Il y a trop de modifications pour un formulaire web. Utilisez l’outil de synchronisation de l’application de bureau.",
    ),
    "Choose a catalog template.": (
        "Elige una plantilla de catálogo.",
        "Choisissez un modèle de catalogue.",
    ),
}
