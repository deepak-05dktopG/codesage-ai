def greet(name):
    """Return a greeting for the given name."""
    return f"hello {name}"


def farewell(name):
    """Return a farewell for the given name."""
    return f"goodbye {name}"


class Greeter:
    """Greets and farewells people loudly."""

    def shout(self, name):
        """Return the greeting in uppercase."""
        return greet(name).upper()

    def whisper(self, name):
        """Return the greeting in lowercase."""
        return greet(name).lower()
