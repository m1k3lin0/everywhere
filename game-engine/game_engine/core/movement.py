"""Scorrimento e spostamenti continui indipendenti dalla politica di collisione."""


class SlidingMovement:
    """Il backend fornisce path_is_free; la ricerca del movimento resta condivisa."""
    def move_axis(self, player, dx, dy):
        """Cerca il massimo tratto libero lungo un asse quando il movimento completo e bloccato."""
        if dx == 0 and dy == 0:
            return

        start = (player.x, player.y)
        end = (player.x + dx, player.y + dy)

        if self.path_is_free(start, end, player.radius):
            player.x, player.y = end
            return

        # Cerchiamo quanto possiamo avanzare prima del muro.
        low, high = 0.0, 1.0

        for _ in range(12):
            fraction = (low + high) / 2
            candidate = (
                start[0] + dx * fraction,
                start[1] + dy * fraction,
            )

            if self.path_is_free(start, candidate, player.radius):
                low = fraction
            else:
                high = fraction

        player.x = start[0] + dx * low
        player.y = start[1] + dy * low

    def move(self, player, dx, dy):
        """Applica il movimento consentito e lo scorrimento lungo gli ostacoli senza attraversarli."""
        start = (player.x, player.y)
        end = (player.x + dx, player.y + dy)

        if self.path_is_free(start, end, player.radius):
            player.x, player.y = end
            return

        # Scorrimento semplice lungo gli assi quando
        # il movimento diagonale incontra un ostacolo.
        self.move_axis(player, dx, 0)
        self.move_axis(player, 0, dy)
