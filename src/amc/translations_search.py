"""Spanish and French texts of search expressions: messages, help and examples."""

SEARCH_TEXTS = {
    # Problems in an expression.
    "(Character {position})": ("(Carácter {position})", "(Caractère {position})"),
    "This text has no closing quote.": (
        "A este texto le faltan las comillas de cierre.",
        "Il manque le guillemet fermant de ce texte.",
    ),
    "This expression has too many parts.": (
        "Esta expresión tiene demasiadas partes.",
        "Cette expression a trop de parties.",
    ),
    "This expression is longer than {limit} characters.": (
        "Esta expresión tiene más de {limit} caracteres.",
        "Cette expression dépasse {limit} caractères.",
    ),
    "This expression is nested too deeply.": (
        "Esta expresión tiene demasiados niveles de paréntesis.",
        "Cette expression a trop de niveaux de parenthèses.",
    ),
    "This search takes too long. Use a shorter expression.": (
        "Esta búsqueda tarda demasiado. Usa una expresión más corta.",
        "Cette recherche prend trop de temps. Utilisez une expression plus courte.",
    ),
    "This regular expression takes too long: {pattern}": (
        "Esta expresión regular tarda demasiado: {pattern}",
        "Cette expression régulière prend trop de temps : {pattern}",
    ),
    "This regular expression is not valid: {reason}": (
        "Esta expresión regular no es válida: {reason}",
        "Cette expression régulière n’est pas valide : {reason}",
    ),
    "Write a field between square brackets, such as [Year].": (
        "Escribe un campo entre corchetes, como [Year].",
        "Écrivez un champ entre crochets, comme [Year].",
    ),
    "Write {right} instead of {wrong}.": (
        "Escribe {right} en lugar de {wrong}.",
        "Écrivez {right} au lieu de {wrong}.",
    ),
    "This date does not exist: {text}": (
        "Esta fecha no existe: {text}",
        "Cette date n’existe pas : {text}",
    ),
    'Put text between plain double quotes, such as "Metropolis".': (
        'Escribe el texto entre comillas dobles rectas, como "Metropolis".',
        'Mettez le texte entre guillemets droits, comme "Metropolis".',
    ),
    "There is no operator {text}.": (
        "No existe el operador {text}.",
        "L’opérateur {text} n’existe pas.",
    ),
    "This number is too large.": ("Este número es demasiado grande.", "Ce nombre est trop grand."),
    "A comma is missing.": ("Falta una coma.", "Il manque une virgule."),
    "The bracket ( is not closed with a ).": (
        "El paréntesis ( no se cierra con ).",
        "La parenthèse ( n’est pas fermée par ).",
    ),
    "There is no ( for this bracket.": (
        "Falta el paréntesis ( de este cierre.",
        "Il manque la parenthèse ( de cette fermeture.",
    ),
    "A value is missing at the end.": (
        "Falta un valor al final.",
        "Il manque une valeur à la fin.",
    ),
    "A value is missing before {text}.": (
        "Falta un valor antes de {text}.",
        "Il manque une valeur avant {text}.",
    ),
    "A value is missing after {text}.": (
        "Falta un valor después de {text}.",
        "Il manque une valeur après {text}.",
    ),
    "Put an operator such as = or and before {text}.": (
        "Escribe un operador, como = o and, antes de {text}.",
        "Écrivez un opérateur, comme = ou and, avant {text}.",
    ),
    "This is not a condition: {text}. Compare it with a value, such as {example}.": (
        "Esto no es una condición: {text}. Compáralo con un valor, como {example}.",
        "Ce n’est pas une condition : {text}. Comparez-le avec une valeur, comme {example}.",
    ),
    "{sign} needs numbers: {text}. Put a name such as {quoted} between quotes, or write (int) or "
    "(float) before a text field.": (
        "{sign} necesita números: {text}. Escribe un nombre como {quoted} entre comillas, o pon "
        "(int) o (float) antes de un campo de texto.",
        "{sign} a besoin de nombres : {text}. Mettez un nom comme {quoted} entre guillemets, ou "
        "écrivez (int) ou (float) avant un champ de texte.",
    ),
    "There is no function {name}. Put text between double quotes.": (
        "No existe la función {name}. Escribe el texto entre comillas dobles.",
        "La fonction {name} n’existe pas. Mettez le texte entre guillemets droits.",
    ),
    "Unknown search field [{name}].": (
        "Campo de búsqueda desconocido: [{name}].",
        "Champ de recherche inconnu : [{name}].",
    ),
    "Unknown search field [{name}]. Did you mean [{close}]?": (
        "Campo de búsqueda desconocido: [{name}]. ¿Querías decir [{close}]?",
        "Champ de recherche inconnu : [{name}]. Vouliez-vous dire [{close}] ?",
    ),
    "{name} cannot be inside any, all, none or count.": (
        "{name} no puede estar dentro de any, all, none o count.",
        "{name} ne peut pas être dans any, all, none ou count.",
    ),
    "{name} needs one value between its brackets.": (
        "{name} necesita un valor entre sus paréntesis.",
        "{name} a besoin d’une valeur entre ses parenthèses.",
    ),
    "{name} needs empty brackets.": (
        "{name} necesita paréntesis vacíos.",
        "{name} a besoin de parenthèses vides.",
    ),
    "{name} needs two or more values, separated by commas.": (
        "{name} necesita dos o más valores, separados por comas.",
        "{name} a besoin de deux valeurs ou plus, séparées par des virgules.",
    ),
    # The window and the lists.
    "An empty expression shows every movie.": (
        "Una expresión vacía muestra todas las películas.",
        "Une expression vide affiche tous les films.",
    ),
    "The expression is correct.": ("La expresión es correcta.", "L’expression est correcte."),
    "Examples. Double-click one to insert it.": (
        "Ejemplos. Haz doble clic en uno para insertarlo.",
        "Exemples. Double-cliquez sur un exemple pour l’insérer.",
    ),
    "Example:": ("Ejemplo:", "Exemple :"),
    "Examples": ("Ejemplos", "Exemples"),
    "Meaning": ("Significado", "Signification"),
    "Fields": ("Campos", "Champs"),
    "Operators": ("Operadores", "Opérateurs"),
    "Functions": ("Funciones", "Fonctions"),
    "Field names and operators": ("Nombres de campos y operadores", "Noms de champs et opérateurs"),
    "Collection": ("Colección", "Collection"),
    # Operators and functions.
    "Matches a regular expression": (
        "Coincide con una expresión regular",
        "Correspond à une expression régulière",
    ),
    "Add, or join text": ("Sumar, o unir texto", "Ajouter, ou joindre du texte"),
    "Subtract": ("Restar", "Soustraire"),
    "Multiply": ("Multiplicar", "Multiplier"),
    "Divide": ("Dividir", "Diviser"),
    "Remainder": ("Resto de una división", "Reste d’une division"),
    "Read as yes or no": ("Leer como sí o no", "Lire comme oui ou non"),
    "Read as a date": ("Leer como fecha", "Lire comme date"),
    "Read as a whole number": ("Leer como número entero", "Lire comme nombre entier"),
    "Read as a number": ("Leer como número", "Lire comme nombre"),
    "Read as text": ("Leer como texto", "Lire comme texte"),
    "Calculate the text of a field": (
        "Calcular el texto de un campo",
        "Calculer le texte d’un champ",
    ),
    "If the left side is true": ("Si la izquierda es cierta", "Si la gauche est vraie"),
    "Otherwise, or if the left side fails": (
        "Si no, o si la izquierda falla",
        "Sinon, ou si la gauche échoue",
    ),
    "Month of a date": ("Mes de una fecha", "Mois d’une date"),
    "The date of today": ("La fecha de hoy", "La date d’aujourd’hui"),
    "Without accents": ("Sin acentos", "Sans accents"),
    "Join texts": ("Unir textos", "Joindre des textes"),
    "At least one Extra": ("Al menos un extra", "Au moins un supplément"),
    "Every Extra": ("Todos los extras", "Tous les suppléments"),
    "No Extra": ("Ningún extra", "Aucun supplément"),
    "Number of Extras": ("Número de extras", "Nombre de suppléments"),
    # Fields.
    "Has a picture": ("Tiene imagen", "A une image"),
    "Number of loans": ("Número de préstamos", "Nombre de prêts"),
    "Favorite": ("Favorita", "Favori"),
    "Number of viewings": ("Número de visionados", "Nombre de visionnages"),
    "Last viewing": ("Último visionado", "Dernier visionnage"),
    # Examples.
    "Movies since 2000 by a director": (
        "Películas de un director desde 2000",
        "Films d’un réalisateur depuis 2000",
    ),
    "Good movies not yet watched": (
        "Buenas películas sin ver",
        "Bons films pas encore vus",
    ),
    "Checked movies from other countries": (
        "Películas marcadas de otros países",
        "Films cochés d’autres pays",
    ),
    "Movies on loan that were lent before": (
        "Películas prestadas que ya se prestaron antes",
        "Films prêtés qui l’ont déjà été",
    ),
    "Movies without a picture": ("Películas sin imagen", "Films sans image"),
    "Movies with a red or orange tag": (
        "Películas con etiqueta roja o naranja",
        "Films avec une étiquette rouge ou orange",
    ),
    "Movies with an Extra of this name": (
        "Películas con un extra de este nombre",
        "Films avec un supplément de ce nom",
    ),
    "Favorites viewed more than once": (
        "Favoritas vistas más de una vez",
        "Favoris vus plus d’une fois",
    ),
    "Movies added in the last 30 days": (
        "Películas añadidas en los últimos 30 días",
        "Films ajoutés ces 30 derniers jours",
    ),
    "Titles that end with a number": (
        "Títulos que terminan en número",
        "Titres qui finissent par un nombre",
    ),
}
