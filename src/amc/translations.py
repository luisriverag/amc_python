"""Desktop command translations. Untranslated labels retain their English wording."""

_COMMANDS = {
    "File": ("Archivo", "Fichier"),
    "Edit": ("Edición", "Édition"),
    "Movie": ("Película", "Film"),
    "Tools": ("Herramientas", "Outils"),
    "View": ("Ver", "Affichage"),
    "Help": ("Ayuda", "Aide"),
    "New Catalog...": ("Nuevo catálogo...", "Nouveau catalogue..."),
    "Open Catalog...": ("Abrir catálogo...", "Ouvrir un catalogue..."),
    "Recent Catalogs": ("Catálogos recientes", "Catalogues récents"),
    "Reload": ("Recargar", "Recharger"),
    "Save As...": ("Guardar como...", "Enregistrer sous..."),
    "Import Catalog...": ("Importar catálogo...", "Importer un catalogue..."),
    "Export...": ("Exportar...", "Exporter..."),
    "Print Preview...": ("Vista previa de impresión...", "Aperçu avant impression..."),
    "Preferences...": ("Preferencias...", "Préférences..."),
    "Exit": ("Salir", "Quitter"),
    "Select All": ("Seleccionar todo", "Tout sélectionner"),
    "Select None": ("Deseleccionar todo", "Tout désélectionner"),
    "Invert Selection": ("Invertir selección", "Inverser la sélection"),
    "Find": ("Buscar", "Rechercher"),
    "Find Next": ("Buscar siguiente", "Suivant"),
    "Find Previous": ("Buscar anterior", "Précédent"),
    "Undo": ("Deshacer", "Annuler"),
    "Redo": ("Rehacer", "Rétablir"),
    "Add Movie": ("Añadir película", "Ajouter un film"),
    "Remove Movie": ("Eliminar película", "Supprimer le film"),
    "Edit Movie": ("Editar película", "Modifier le film"),
    "Picture": ("Imagen", "Image"),
    "View Picture...": ("Ver imagen...", "Afficher l’image..."),
    "Copy URL": ("Copiar URL", "Copier l’URL"),
    "Copy File Path": ("Copiar ruta del archivo", "Copier le chemin du fichier"),
    "Copy Picture": ("Copiar imagen", "Copier l’image"),
    "Paste Picture": ("Pegar imagen", "Coller l’image"),
    "Statistics...": ("Estadísticas...", "Statistiques..."),
    "Duplicates...": ("Duplicados...", "Doublons..."),
    "Copy Movies": ("Copiar películas", "Copier les films"),
    "Paste Movies": ("Pegar películas", "Coller les films"),
    "Cut Movies": ("Cortar películas", "Couper les films"),
    "Duplicate Movies": ("Duplicar películas", "Dupliquer les films"),
}


def command_label(language: str, label: str) -> str:
    if language not in ("es", "fr") or label not in _COMMANDS:
        return label
    return _COMMANDS[label][int(language == "fr")]
