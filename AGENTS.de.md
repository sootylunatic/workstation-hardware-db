[English](AGENTS.md) · **Deutsch** · [Magyar](AGENTS.hu.md)

# Regeln für KI-Agenten, die zu diesem Repo beitragen

- Niemals Produktdaten oder Quellen erfinden. Unbekannt = `null`.
- Keine elektrischen Lanes aus der physischen Slotgröße und keine Board-Verdrahtung aus der
  Lane-Anzahl der CPU ableiten. Abgeleitete Werte nur in den abgesicherten Fällen aus
  docs/architecture.de.md („Abgeleitete Werte“), mit Verweis auf die Spezifikation, aus der sie
  stammen.
- Jeder Wert braucht einen Claim: wörtliches Zitat + physische PDF-Seite eines offiziellen
  Herstellerdokuments (Handbuch, Datenblatt, QuickSpecs, PSREF, Service-Handbuch,
  Spezifikationsseite des Herstellers). Foren, Shops und Testberichte sind keine Quellen.
- LLM-Ausgaben sind Entwürfe: als `method: llm` mit wörtlichem Zitat und Seite markieren, Status
  höchstens `source_supported`; niemals `human_verified`.
- `data/products/approved/` nicht bearbeiten: Dieser Ordner wird vom Review-Editor des
  Maintainers geschrieben. Änderungen dort stattdessen in der Beschreibung eines Issues oder
  Pull Requests vorschlagen.
- Echte Datensätze gehören nach `data/products/<hersteller>/<id>.yaml`, oder einen Entwurf direkt
  in `data/drafts/` korrigieren. Synthetische Fixtures nur in `tests/` mit `synthetic: true` (der
  Loader weist sie als Live-Daten zurück).
- Vor einem PR `scripts/build-site.sh` ausführen (oder `make test` und `make validate-public`).
- Keine Preisverfolgung und kein Scraping von Marktplätzen; nur Suchlinks.

Siehe [CONTRIBUTING.de.md](CONTRIBUTING.de.md).
