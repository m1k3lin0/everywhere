"""Contratti per sostituire fisica e frontend senza cambiare il world builder."""

from typing import Protocol
from .player import Player


class CollisionService(Protocol):
    """Un sistema di collisione applica solo lo spostamento consentito."""

    def move(self, player: Player, dx: float, dy: float):
        """Aggiorna la posizione del giocatore rispettando ostacoli e copertura."""
        ...


class GameFrontend(Protocol):
    """Frontend costruito dalla factory della CLI; il backend attuale e Panda3D."""

    def set_start_position(self, lat: float, lon: float):
        """Imposta la partenza geografica, scegliendo uno spawn sicuro se occupata."""
        ...

    def run(self):
        """Avvia il ciclo di input, simulazione e presentazione del backend."""
        ...

    def destroy(self):
        """Annulla i lavori pendenti e chiude le risorse del backend."""
        ...

