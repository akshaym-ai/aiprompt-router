class Note:
    def __init__(self, title, tags=[]):
        self.title = title
        self.tags = tags

    def add_tag(self, tag):
        if tag not in self.tags:
            self.tags.append(tag)


def copy_note(note, title):
    """A new note with the same tags."""
    return Note(title, note.tags)
