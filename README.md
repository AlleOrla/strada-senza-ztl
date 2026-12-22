# Strada senza ZTL

App web che calcola il percorso in auto evitando le ZTL italiane registrate su OpenStreetMap. Funziona dal browser del telefono e del PC, e si può aggiungere alla schermata Home.

- Aggira le ZTL lungo la strada.
- Se la destinazione è dentro una ZTL, porta appena fuori e indica il tratto a piedi.
- Guida con il GPS e la voce. Se sbagli strada, ricalcola continuando a evitare le ZTL.
- Avvisa quando per una città mancano i dati.

## Attenzione

I dati non coprono tutta l'Italia e possono essere vecchi o sbagliati. **I segnali sulla strada valgono sempre più di questa app.** Le ZTL vengono evitate a qualsiasi ora, perché gli orari registrati non sono abbastanza affidabili.

## File

| File | A cosa serve |
| --- | --- |
| `index.html` | L'app pubblicata. Viene generata: non modificarla a mano |
| `modello.html` | Il codice dell'app, senza i dati. Le modifiche si fanno qui |
| `dati_ztl.json` | Zone, varchi e città senza dati |
| `aggiorna_dati.py` | Scarica i dati aggiornati da OpenStreetMap |
| `crea_mappa.py` | Unisce modello e dati, e scrive `index.html`, icone, `sw.js` e `manifest.webmanifest` |

## Aggiornare le ZTL

Serve solo Python 3, senza librerie aggiuntive.

```
python aggiorna_dati.py
python crea_mappa.py
```

Poi carica su GitHub `dati_ztl.json` e `index.html`. Il download può durare a lungo se il server di OpenStreetMap è occupato. Se si interrompe, riprendi con `python aggiorna_dati.py --cache`.

## Servizi usati

- Percorsi: Valhalla, sul server pubblico di FOSSGIS
- Ricerca indirizzi: Photon, di Komoot
- Sfondo della mappa: OpenFreeMap

Gli indirizzi cercati e la posizione di partenza vengono inviati a questi servizi per calcolare il percorso.

## Licenza dei dati

Dati © i contributori di [OpenStreetMap](https://www.openstreetmap.org/copyright), con licenza ODbL.
