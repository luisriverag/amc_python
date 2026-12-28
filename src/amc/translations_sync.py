"""Spanish and French texts of the sync windows and their notes."""

SYNC_TEXTS = {
    "Choose Both to remember this pair with one persistent ID.": (
        "Elige Ambas para recordar este par con un ID persistente.",
        "Choisissez Les deux pour enregistrer cette paire avec un identifiant persistant.",
    ),
    "Too many manual pairs.": ("Demasiados pares manuales.", "Trop de paires manuelles."),
    "Filter": ("Filtrar", "Filtrer"),
    "Use suggestions on all pages": (
        "Usar sugerencias en todas las páginas",
        "Utiliser les suggestions sur toutes les pages",
    ),
    # Kinds of rows, and choices.
    "Changed in both": ("Cambiado en ambas", "Modifié dans les deux"),
    "Changed in this copy": ("Cambiado aquí", "Modifié ici"),
    "Changed in other copy": ("Cambiado en la otra", "Modifié dans l’autre"),
    "Can be combined": ("Se puede combinar", "Peut être combiné"),
    "New in this copy": ("Nueva aquí", "Nouveau ici"),
    "New in other copy": ("Nueva en la otra", "Nouveau dans l’autre"),
    "Deleted in this copy": ("Eliminada aquí", "Supprimé ici"),
    "Deleted in other copy": ("Eliminada en la otra", "Supprimé dans l’autre"),
    "Both copies changed this value in different ways. Choose one of them.": (
        "Las dos copias cambiaron este valor de forma distinta. Elige una.",
        "Les deux copies ont modifié cette valeur différemment. Choisissez-en une.",
    ),
    "One copy does not have this movie any more, but the movie changed in the other copy or is "
    "on loan. Keep it in both copies, or delete it in both.": (
        "Una copia ya no tiene esta película, pero cambió en la otra copia o está prestada. "
        "Consérvala en ambas copias o elimínala en ambas.",
        "Une copie n’a plus ce film, mais il a changé dans l’autre copie ou il est prêté. "
        "Gardez-le dans les deux copies, ou supprimez-le dans les deux.",
    ),
    "Only this copy changed the value.": (
        "Solo esta copia cambió el valor.",
        "Seule cette copie a modifié la valeur.",
    ),
    "Only the other copy changed the value.": (
        "Solo la otra copia cambió el valor.",
        "Seule l’autre copie a modifié la valeur.",
    ),
    "Both copies have changes that fit together.": (
        "Los cambios de las dos copias son compatibles.",
        "Les modifications des deux copies sont compatibles.",
    ),
    "This movie is new here. Copying it keeps its persistent ID.": (
        "Esta película es nueva aquí. Al copiarla conserva su ID persistente.",
        "Ce film est nouveau ici. La copie garde son ID persistant.",
    ),
    "This movie is new in the other copy. Copying it keeps its persistent ID.": (
        "Esta película es nueva en la otra copia. Al copiarla conserva su ID persistente.",
        "Ce film est nouveau dans l’autre copie. La copie garde son ID persistant.",
    ),
    "This copy deleted the movie. The other copy did not change it.": (
        "Esta copia eliminó la película. La otra copia no la cambió.",
        "Cette copie a supprimé le film. L’autre copie ne l’a pas modifié.",
    ),
    "The other copy deleted the movie. This copy did not change it.": (
        "La otra copia eliminó la película. Esta copia no la cambió.",
        "L’autre copie a supprimé le film. Cette copie ne l’a pas modifié.",
    ),
    "This copy": ("Esta copia", "Cette copie"),
    "Other copy": ("Otra copia", "Autre copie"),
    "Common copy": ("Copia común", "Copie commune"),
    "Combine": ("Combinar", "Combiner"),
    "Choice": ("Elección", "Choix"),
    "Delete in Both": ("Eliminar en ambas", "Supprimer dans les deux"),
    "This no.": ("N.º aquí", "N° ici"),
    "Other no.": ("N.º otra", "N° autre"),
    "Reason": ("Motivo", "Raison"),
    "Use This Copy": ("Usar esta copia", "Utiliser cette copie"),
    "Use Other Copy": ("Usar la otra copia", "Utiliser l’autre copie"),
    "Keep or Copy Movie": ("Conservar o copiar", "Garder ou copier le film"),
    "No Choice": ("Sin elección", "Aucun choix"),
    # The first window.
    "A sync compares two copies of a catalog, such as on a desktop and a laptop, with the common "
    "copy. That is the catalog as it was after the last sync.": (
        "Una sincronización compara dos copias de un catálogo, por ejemplo de un ordenador de "
        "sobremesa y un portátil, con la copia común. Esta es el catálogo tal como estaba después "
        "de la última sincronización.",
        "Une synchronisation compare deux copies d’un catalogue, par exemple sur un ordinateur "
        "fixe et un portable, avec la copie commune. C’est le catalogue tel qu’il était après la "
        "dernière synchronisation.",
    ),
    "The first time, use Prepare Copies. It gives every movie a persistent ID and makes the "
    "files. Catalogs that were copied without these IDs can only be paired by hand.": (
        "La primera vez, usa Preparar copias. Da a cada película un ID persistente y crea los "
        "archivos. Los catálogos copiados sin estos ID solo se pueden emparejar a mano.",
        "La première fois, utilisez Préparer les copies. Chaque film reçoit un ID persistant et "
        "les fichiers sont créés. Les catalogues copiés sans ces ID ne peuvent être associés qu’à "
        "la main.",
    ),
    "Prepare Copies...": ("Preparar copias...", "Préparer les copies..."),
    "Choose the other copy and the common copy first.": (
        "Elige primero la otra copia y la copia común.",
        "Choisissez d’abord l’autre copie et la copie commune.",
    ),
    "Save the common copy as": ("Guardar la copia común como", "Enregistrer la copie commune sous"),
    "Save the second working copy as": (
        "Guardar la segunda copia de trabajo como",
        "Enregistrer la deuxième copie de travail sous",
    ),
    "The copies are ready.\n\nTake this file to the other computer and work with it there:"
    "\n{other}\n\nDo not change the common copy. Every sync needs it:\n{common}": (
        "Las copias están listas.\n\nLleva este archivo al otro ordenador y trabaja allí con él:"
        "\n{other}\n\nNo cambies la copia común. Cada sincronización la necesita:\n{common}",
        "Les copies sont prêtes.\n\nPortez ce fichier sur l’autre ordinateur et travaillez-y avec "
        "lui :\n{other}\n\nNe modifiez pas la copie commune. Chaque synchronisation en a besoin :"
        "\n{common}",
    ),
    # Progress.
    "Making the copies...": ("Creando las copias...", "Création des copies..."),
    "Comparing the copies...": ("Comparando las copias...", "Comparaison des copies..."),
    "Checking the choices...": ("Comprobando las elecciones...", "Vérification des choix..."),
    "Writing both copies...": ("Escribiendo ambas copias...", "Écriture des deux copies..."),
    "Saving the common copy...": (
        "Guardando la copia común...",
        "Enregistrement de la copie commune...",
    ),
    "Putting the files back...": ("Restaurando los archivos...", "Restauration des fichiers..."),
    # The review.
    "All differences": ("Todas las diferencias", "Toutes les différences"),
    "{shown} of {total} rows": ("{shown} de {total} filas", "{shown} lignes sur {total}"),
    "The first {shown} of {total} rows. Use Show or Find for the others.": (
        "Las primeras {shown} de {total} filas. Usa Mostrar o Buscar para ver las demás.",
        "Les {shown} premières lignes sur {total}. Utilisez Afficher ou Rechercher pour les autres.",
    ),
    "{count} of {total} differences have a choice": (
        "{count} de {total} diferencias tienen una elección",
        "{count} différences sur {total} ont un choix",
    ),
    "Choose for": ("Elegir para", "Choisir pour"),
    "the selected rows": ("las filas seleccionadas", "les lignes sélectionnées"),
    "every row of this list": ("todas las filas de esta lista", "toutes les lignes de cette liste"),
    "Choose All One-Sided Changes": (
        "Elegir todos los cambios de una sola copia",
        "Choisir toutes les modifications d’une seule copie",
    ),
    "This also chooses {count} deletion(s) of movies that the other copy did not change. You can "
    "look at them before you synchronize.": (
        "Esto también elige {count} eliminación(es) de películas que la otra copia no cambió. "
        "Puedes revisarlas antes de sincronizar.",
        "Cela choisit aussi {count} suppression(s) de films que l’autre copie n’a pas modifiés. "
        "Vous pouvez les vérifier avant de synchroniser.",
    ),
    "{count} movie(s) of the Pairs page can be the same in both copies. Pair them first, or each "
    "copy gets them twice.": (
        "{count} película(s) de la página Pares pueden ser la misma en ambas copias. Emparéjalas "
        "antes, o cada copia las tendrá dos veces.",
        "{count} film(s) de la page Paires peuvent être les mêmes dans les deux copies. "
        "Associez-les d’abord, sinon chaque copie les aura deux fois.",
    ),
    "This choice does not fit these rows.": (
        "Esta elección no sirve para estas filas.",
        "Ce choix ne convient pas à ces lignes.",
    ),
    "“{title}” is lent to {name}. Delete it in both copies? Its loan ends without a return.": (
        "«{title}» está prestada a {name}. ¿Eliminarla en ambas copias? El préstamo termina sin "
        "devolución.",
        "« {title} » est prêté à {name}. Le supprimer dans les deux copies ? Le prêt se termine "
        "sans retour.",
    ),
    "{count} of these movies are on loan, such as “{title}”. They have no choice yet. Select them "
    "one by one to delete them.": (
        "{count} de estas películas están prestadas, como «{title}». Siguen sin elección. "
        "Selecciónalas una a una para eliminarlas.",
        "{count} de ces films sont prêtés, comme « {title} ». Ils n’ont pas encore de choix. "
        "Sélectionnez-les un par un pour les supprimer.",
    ),
    "Select one row to see its values.": (
        "Selecciona una fila para ver sus valores.",
        "Sélectionnez une ligne pour voir ses valeurs.",
    ),
    "{count} rows selected.": ("{count} filas seleccionadas.", "{count} lignes sélectionnées."),
    "Movies with a value in this field: {count}": (
        "Películas con un valor en este campo: {count}",
        "Films avec une valeur dans ce champ : {count}",
    ),
    "Choose Combine to remember this pair with one persistent ID.": (
        "Elige Combinar para recordar este par con un solo ID persistente.",
        "Choisissez Combiner pour retenir cette paire avec un seul ID persistant.",
    ),
    "Warning: this movie is lent to {name}.": (
        "Atención: esta película está prestada a {name}.",
        "Attention : ce film est prêté à {name}.",
    ),
    "Changed since the common copy:": (
        "Cambios desde la copia común:",
        "Modifications depuis la copie commune :",
    ),
    "Not compared": ("Sin comparar", "Non comparé"),
    # Pairs.
    "Pairs": ("Pares", "Paires"),
    "Pair": ("Emparejar", "Associer"),
    "Paired": ("Emparejada", "Associé"),
    "Suggestion": ("Sugerencia", "Suggestion"),
    "Pair Selected": ("Emparejar selección", "Associer la sélection"),
    "Separate Pair": ("Separar par", "Séparer la paire"),
    "These movies have different IDs. Nothing is paired by itself.": (
        "Estas películas tienen ID distintos. Nada se empareja solo.",
        "Ces films ont des ID différents. Rien n’est associé tout seul.",
    ),
    "The same earlier movie": ("La misma película anterior", "Le même ancien film"),
    "The same web address": ("La misma dirección web", "La même adresse web"),
    "The same title and year": ("El mismo título y año", "Le même titre et la même année"),
    "Select the same movie in both copies. The record of the common copy is optional. Without it, "
    "every difference is a conflict.": (
        "Selecciona la misma película en ambas copias. El registro de la copia común es opcional. "
        "Sin él, cada diferencia es un conflicto.",
        "Sélectionnez le même film dans les deux copies. La fiche de la copie commune est "
        "facultative. Sans elle, chaque différence est un conflit.",
    ),
    "Select a movie of this copy and one of the other copy.": (
        "Selecciona una película de esta copia y una de la otra.",
        "Sélectionnez un film de cette copie et un de l’autre.",
    ),
    # Writing.
    "Synchronize": ("Sincronizar", "Synchroniser"),
    "Synchronize Both Copies": ("Sincronizar ambas copias", "Synchroniser les deux copies"),
    "These choices cannot be written. Nothing was changed.": (
        "Estas elecciones no se pueden escribir. No se cambió nada.",
        "Ces choix ne peuvent pas être écrits. Rien n’a été modifié.",
    ),
    "Leave These Choices Out": ("Omitir estas elecciones", "Laisser ces choix de côté"),
    "Both files get a backup first. If one file cannot be written, both stay as they are. The "
    "Undo list of this catalog starts again.": (
        "Antes se hace una copia de seguridad de ambos archivos. Si uno no se puede escribir, los "
        "dos quedan como están. La lista de Deshacer de este catálogo empieza de nuevo.",
        "Les deux fichiers sont d’abord sauvegardés. Si l’un ne peut pas être écrit, les deux "
        "restent inchangés. La liste Annuler de ce catalogue recommence à zéro.",
    ),
    "Sync Finished": ("Sincronización terminada", "Synchronisation terminée"),
    "Both copies are synchronized.": (
        "Ambas copias están sincronizadas.",
        "Les deux copies sont synchronisées.",
    ),
    "Both copies are synchronized. Every difference is settled.": (
        "Ambas copias están sincronizadas. Todas las diferencias están resueltas.",
        "Les deux copies sont synchronisées. Toutes les différences sont réglées.",
    ),
    "Both copies are synchronized. {count} difference(s) still have no choice.": (
        "Ambas copias están sincronizadas. {count} diferencia(s) siguen sin elección.",
        "Les deux copies sont synchronisées. {count} différence(s) n’ont pas encore de choix.",
    ),
    "Both copies have the same values. There is nothing to synchronize.": (
        "Ambas copias tienen los mismos valores. No hay nada que sincronizar.",
        "Les deux copies ont les mêmes valeurs. Il n’y a rien à synchroniser.",
    ),
    "The common copy is older than both copies. Save a new common copy?": (
        "La copia común es más antigua que ambas copias. ¿Guardar una nueva copia común?",
        "La copie commune est plus ancienne que les deux copies. Enregistrer une nouvelle copie "
        "commune ?",
    ),
    "Backups from before the sync:\n{left}\n{right}": (
        "Copias de seguridad de antes de la sincronización:\n{left}\n{right}",
        "Sauvegardes d’avant la synchronisation :\n{left}\n{right}",
    ),
    "The next sync needs a new common copy. Save it now. It replaces the old one, which gets a "
    "backup:\n{path}": (
        "La próxima sincronización necesita una nueva copia común. Guárdala ahora. Sustituye a la "
        "antigua, de la que se hace una copia de seguridad:\n{path}",
        "La prochaine synchronisation a besoin d’une nouvelle copie commune. Enregistrez-la "
        "maintenant. Elle remplace l’ancienne, qui est sauvegardée :\n{path}",
    ),
    "The common copy is saved. Keep it, and do not change it:\n{path}": (
        "La copia común está guardada. Consérvala y no la cambies:\n{path}",
        "La copie commune est enregistrée. Gardez-la et ne la modifiez pas :\n{path}",
    ),
    "Save Common Copy": ("Guardar copia común", "Enregistrer la copie commune"),
    "Save Common Copy As...": (
        "Guardar copia común como...",
        "Enregistrer la copie commune sous...",
    ),
    "Undo This Sync": ("Deshacer esta sincronización", "Annuler cette synchronisation"),
    "Compare Again": ("Comparar de nuevo", "Comparer à nouveau"),
    "Put back the files from before this sync?": (
        "¿Restaurar los archivos de antes de esta sincronización?",
        "Remettre les fichiers d’avant cette synchronisation ?",
    ),
    "The files are as they were before the sync.": (
        "Los archivos están como antes de la sincronización.",
        "Les fichiers sont comme avant la synchronisation.",
    ),
    "Close without a new common copy? The next sync then compares with the old one, and shows "
    "more differences.": (
        "¿Cerrar sin una nueva copia común? La próxima sincronización comparará con la antigua y "
        "mostrará más diferencias.",
        "Fermer sans nouvelle copie commune ? La prochaine synchronisation comparera avec "
        "l’ancienne et montrera plus de différences.",
    ),
    # Errors.
    "{message}": ("{message}", "{message}"),
    "{file}: {reason}": ("{file}: {reason}", "{file} : {reason}"),
    "No catalog was changed. Correct the problem, then compare again.": (
        "No se cambió ningún catálogo. Corrige el problema y compara de nuevo.",
        "Aucun catalogue n’a été modifié. Corrigez le problème, puis comparez à nouveau.",
    ),
    "The sync stopped halfway. Check these files before you go on.": (
        "La sincronización se detuvo a medias. Revisa estos archivos antes de seguir.",
        "La synchronisation s’est arrêtée à mi-chemin. Vérifiez ces fichiers avant de continuer.",
    ),
    "{file} is as it was before. Its backup is {backup}": (
        "{file} está como antes. Su copia de seguridad es {backup}",
        "{file} est comme avant. Sa sauvegarde est {backup}",
    ),
    "{file} could not be put back. Its contents from before are in {backup}": (
        "{file} no se pudo restaurar. Su contenido anterior está en {backup}",
        "{file} n’a pas pu être remis en place. Son contenu d’avant est dans {backup}",
    ),
    "{file} cannot be reached now. Its contents from before are in {backup}": (
        "No se puede acceder a {file}. Su contenido anterior está en {backup}",
        "{file} est inaccessible. Son contenu d’avant est dans {backup}",
    ),
    "To restore it: {command}": ("Para restaurarlo: {command}", "Pour le restaurer : {command}"),
    "The sync is finished, but {file} cannot be read now. Open it again.": (
        "La sincronización terminó, pero {file} no se puede leer ahora. Ábrelo de nuevo.",
        "La synchronisation est terminée, mais {file} est illisible pour le moment. Rouvrez-le.",
    ),
    "{name}: {file} is an AMC file and cannot hold these letters. Save it as JSON first.": (
        "{name}: {file} es un archivo AMC y no admite estas letras. Guárdalo antes como JSON.",
        "{name} : {file} est un fichier AMC et n’accepte pas ces lettres. Enregistrez-le d’abord "
        "en JSON.",
    ),
    "“{title}” · {field}: {file} is an AMC file and holds Western European letters only. Save it "
    "as JSON first.": (
        "«{title}» · {field}: {file} es un archivo AMC y solo admite letras de Europa occidental. "
        "Guárdalo antes como JSON.",
        "« {title} » · {field} : {file} est un fichier AMC et n’accepte que les lettres d’Europe "
        "occidentale. Enregistrez-le d’abord en JSON.",
    ),
    "“{title}” · {field}: {file} is an AMC file and cannot hold this number.": (
        "«{title}» · {field}: {file} es un archivo AMC y no admite este número.",
        "« {title} » · {field} : {file} est un fichier AMC et n’accepte pas ce nombre.",
    ),
    "“{title}” · {field}: {file} is an AMC file and holds ratings with one decimal only.": (
        "«{title}» · {field}: {file} es un archivo AMC y solo admite notas con un decimal.",
        "« {title} » · {field} : {file} est un fichier AMC et n’accepte que les notes à une "
        "décimale.",
    ),
    "“{title}” · {field}: {file} is an AMC file and holds dates such as 2024-12-31 only.": (
        "«{title}» · {field}: {file} es un archivo AMC y solo admite fechas como 2024-12-31.",
        "« {title} » · {field} : {file} est un fichier AMC et n’accepte que les dates comme "
        "2024-12-31.",
    ),
    # The summary.
    "{file}: {fields} changed value(s) in {movies} movie(s), {added} movie(s) added, {removed} "
    "movie(s) deleted, {settings} catalog setting(s) changed.": (
        "{file}: {fields} valor(es) cambiado(s) en {movies} película(s), {added} película(s) "
        "añadida(s), {removed} película(s) eliminada(s), {settings} ajuste(s) del catálogo "
        "cambiado(s).",
        "{file} : {fields} valeur(s) modifiée(s) dans {movies} film(s), {added} film(s) "
        "ajouté(s), {removed} film(s) supprimé(s), {settings} réglage(s) du catalogue modifié(s).",
    ),
    "{file} does not change.": ("{file} no cambia.", "{file} ne change pas."),
    "“{title}” gets number {new} in {file}, because number {old} is used.": (
        "«{title}» recibe el número {new} en {file}, porque el número {old} está en uso.",
        "« {title} » reçoit le numéro {new} dans {file}, car le numéro {old} est utilisé.",
    ),
    "Warning: “{title}” (#{number}) is lent to {borrower} and is deleted in {file}.": (
        "Atención: «{title}» (n.º {number}) está prestada a {borrower} y se elimina en {file}.",
        "Attention : « {title} » (n° {number}) est prêté à {borrower} et est supprimé dans {file}.",
    ),
    "Custom fields added to {file}: {names}": (
        "Campos personalizados añadidos a {file}: {names}",
        "Champs personnalisés ajoutés à {file} : {names}",
    ),
    "{count} value(s) of the custom field {name} do not fit its new type. They are deleted in "
    "{file}, such as: {example}": (
        "{count} valor(es) del campo personalizado {name} no encajan en su nuevo tipo. Se "
        "eliminan en {file}, por ejemplo: {example}",
        "{count} valeur(s) du champ personnalisé {name} ne conviennent pas à son nouveau type. "
        "Elles sont supprimées dans {file}, par exemple : {example}",
    ),
    "Picture files copied to the folder of {file}: {count}": (
        "Archivos de imagen copiados a la carpeta de {file}: {count}",
        "Fichiers image copiés dans le dossier de {file} : {count}",
    ),
    "Linked pictures that were not found: {count}, such as {name}. The links are copied, the "
    "files are not.": (
        "Imágenes enlazadas no encontradas: {count}, como {name}. Se copian los enlaces, no los "
        "archivos.",
        "Images liées introuvables : {count}, comme {name}. Les liens sont copiés, pas les "
        "fichiers.",
    ),
    "Pictures outside the catalog folder: {count}, such as {name}. The links are copied, the "
    "files are not.": (
        "Imágenes fuera de la carpeta del catálogo: {count}, como {name}. Se copian los enlaces, "
        "no los archivos.",
        "Images hors du dossier du catalogue : {count}, comme {name}. Les liens sont copiés, pas "
        "les fichiers.",
    ),
    "{file} has no place for some values of “{title}”: {names}. They stay in the other catalog.": (
        "{file} no tiene sitio para algunos valores de «{title}»: {names}. Se quedan en el otro "
        "catálogo.",
        "{file} n’a pas de place pour certaines valeurs de « {title} » : {names}. Elles restent "
        "dans l’autre catalogue.",
    ),
    "{count} linked picture(s) are not copied. Copy the picture folder as well.": (
        "{count} imagen(es) enlazada(s) no se copian. Copia también la carpeta de imágenes.",
        "{count} image(s) liée(s) ne sont pas copiées. Copiez aussi le dossier des images.",
    ),
    # What is not compared.
    "Movie numbers and the order of the movies are not compared. {count} movie(s) have another "
    "number in the other copy.": (
        "Los números y el orden de las películas no se comparan. {count} película(s) tienen otro "
        "número en la otra copia.",
        "Les numéros et l’ordre des films ne sont pas comparés. {count} film(s) ont un autre "
        "numéro dans l’autre copie.",
    ),
    "Pictures and media files on disk are not opened when both copies have the same link. A "
    "picture that you replaced under the same name does not show.": (
        "Las imágenes y los archivos multimedia del disco no se abren cuando ambas copias tienen "
        "el mismo enlace. Una imagen sustituida con el mismo nombre no aparece.",
        "Les images et les fichiers multimédias du disque ne sont pas ouverts quand les deux "
        "copies ont le même lien. Une image remplacée sous le même nom n’apparaît pas.",
    ),
    "The table columns and the places of custom fields differ. Each copy keeps its own.": (
        "Las columnas de la tabla y la posición de los campos personalizados difieren. Cada copia "
        "conserva las suyas.",
        "Les colonnes du tableau et la place des champs personnalisés diffèrent. Chaque copie "
        "garde les siennes.",
    ),
    "The table columns and the places of custom fields are the same.": (
        "Las columnas de la tabla y la posición de los campos personalizados son iguales.",
        "Les colonnes du tableau et la place des champs personnalisés sont identiques.",
    ),
    "Duplicate groups that you dismissed differ. Each copy keeps its own list.": (
        "Los grupos de duplicados descartados difieren. Cada copia conserva su lista.",
        "Les groupes de doublons écartés diffèrent. Chaque copie garde sa liste.",
    ),
    "The script that filled a field is not compared. It is copied with the value of the field.": (
        "El guion que rellenó un campo no se compara. Se copia con el valor del campo.",
        "Le script qui a rempli un champ n’est pas comparé. Il est copié avec la valeur du champ.",
    ),
    "An AMC file has no place for some values of {count} movie(s): {names}. They stay in the "
    "other catalog.": (
        "Un archivo AMC no tiene sitio para algunos valores de {count} película(s): {names}. Se "
        "quedan en el otro catálogo.",
        "Un fichier AMC n’a pas de place pour certaines valeurs de {count} film(s) : {names}. "
        "Elles restent dans l’autre catalogue.",
    ),
    "These custom fields of {file} cannot be read, so they are not compared: {names}": (
        "Estos campos personalizados de {file} no se pueden leer, así que no se comparan: {names}",
        "Ces champs personnalisés de {file} sont illisibles, donc ils ne sont pas comparés : "
        "{names}",
    ),
    "The loan history cannot be read, so it is not compared.": (
        "El historial de préstamos no se puede leer, así que no se compara.",
        "L’historique des prêts est illisible, donc il n’est pas comparé.",
    ),
    # Names of fields and values.
    "Same movie": ("Misma película", "Même film"),
    "Loan": ("Préstamo", "Prêt"),
    "Viewings": ("Visionados", "Visionnages"),
    "Favorite": ("Favorita", "Favori"),
    "Borrower names": ("Nombres de prestatarios", "Noms des emprunteurs"),
    "Fields locked for scripts": (
        "Campos bloqueados para guiones",
        "Champs verrouillés pour les scripts",
    ),
    "Archive of merged movies": ("Archivo de películas fusionadas", "Archive des films fusionnés"),
    "Earlier IDs of merged movies": (
        "ID anteriores de películas fusionadas",
        "Anciens ID des films fusionnés",
    ),
    "Catalog owner": ("Propietario del catálogo", "Propriétaire du catalogue"),
    "Catalog site": ("Sitio web del catálogo", "Site web du catalogue"),
    "Catalog description": ("Descripción del catálogo", "Description du catalogue"),
    "Catalog e-mail address": ("Correo del catálogo", "E-mail du catalogue"),
    "Custom field {name}": ("Campo personalizado {name}", "Champ personnalisé {name}"),
    "Settings of custom field {name}": (
        "Ajustes del campo personalizado {name}",
        "Réglages du champ personnalisé {name}",
    ),
    "Extra value {name}": ("Valor adicional {name}", "Valeur supplémentaire {name}"),
    "Collection details: {name}": (
        "Detalles de colección: {name}",
        "Détails de collection : {name}",
    ),
    "Other data: {name}": ("Otros datos: {name}", "Autres données : {name}"),
    "Default for new movies: {name}": (
        "Valor inicial para películas nuevas: {name}",
        "Valeur par défaut des nouveaux films : {name}",
    ),
    "Stored picture, {size} KB": ("Imagen guardada, {size} KB", "Image intégrée, {size} Ko"),
    "(untitled)": ("(sin título)", "(sans titre)"),
}
