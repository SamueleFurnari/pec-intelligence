# Avvio docker

docker compose up -d

# Controllo stato

docker compose ps

# Verifica postgres

docker exec pec-postgres pg_isready -U pec_user -d pec_intelligence
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT version();"

# Verifica qdrant

http://localhost:6333/dashboard

# Python

Scegliamo la 3.12 per cercare di prevenire più possibile errori con docling, poi la alziamo

winget install Python.Python.3.12

py --list

py -3.12 -m venv .venv

.\.venv\Scripts\Activate.ps1
python --version

python -m pip install openai python-dotenv pydantic

# Test open ai ed embedding
python -m app.test_azure
python -m app.test_embeddings

# Docling
python -m pip install docling

Verifica installazione
python -c "from docling.document_converter import DocumentConverter; print('Docling OK')"

python -m app.test_docling .\data\test\test.docx

definire anche xslt e pptx

# Interazione con postgres

Eseguire script con:
Get-Content .\db\001_initial_schema.sql -Raw |
    docker exec -i pec-postgres `
    psql -v ON_ERROR_STOP=1 -U pec_user -d pec_intelligence

Eseguire query di verifica con:
docker exec pec-postgres `
    psql -U pec_user -d pec_intelligence `
    -c "\dt"

Installare driver con
python -m pip install "psycopg[binary]"

# Test importatore
python -m app.import_pec .\archive-test

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT id, subject, received_at_utc FROM pec_messages;"

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT 'PEC' AS tipo, COUNT(*) FROM pec_messages UNION ALL SELECT 'Destinatari', COUNT(*) FROM pec_recipients UNION ALL SELECT 'Allegati', COUNT(*) FROM pec_attachments UNION ALL SELECT 'Documenti', COUNT(*) FROM documents;"

# Test estrattore
python -m app.extract_attachments --limit 3

Verificare testo estratto
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT d.id, a.saved_filename, d.extraction_status, LENGTH(d.extracted_text) AS caratteri, d.extraction_engine FROM documents d JOIN pec_attachments a ON a.id = d.attachment_id ORDER BY d.id;"

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT a.saved_filename, LEFT(d.extracted_text, 500) AS anteprima FROM documents d JOIN pec_attachments a ON a.id = d.attachment_id WHERE d.extraction_status = 'completed' LIMIT 3;"

# Llamaindex + qdrant client + componenti llama per embeding con azure openai e qdrant
python -m pip install `
  llama-index-core `
  llama-index-embeddings-azure-openai `
  llama-index-vector-stores-qdrant `
  qdrant-client

  Verificabile con
  python -c "from llama_index.core import VectorStoreIndex; from llama_index.vector_stores.qdrant import QdrantVectorStore; from llama_index.embeddings.azure_openai import AzureOpenAIEmbedding; print('LlamaIndex OK')"

  # Qdrant
  Eseguire setup con python -m app.setup_qdrant

  E' possibile verificare che sia stata creata aprendo la url http://localhost:6333/dashboard#/collections

  # Indicizzazione
  Chunk da 512 con overlap di 64

  python -m app.index_documents --limit 5

  # Sincronizzatore
  Per ogni documento calcoleremo un fingerprint SHA-256 che include:
- Testo estratto.
- Identificativo PEC e metadati utilizzati nell'indicizzazione.
- Nome dell'eventuale allegato.
- Modello di embeddings.
- Dimensione dei chunk e overlap.
- Versione della nostra configurazione di indicizzazione.

Questo è necessario perché un documento potrebbe non cambiare, ma potremmo decidere di utilizzare un modello embeddings differente.

In quel caso l'indice dovrà essere ricostruito.

Il codice è idempotente: aggiorna solo se cambia il fingerprint. Se cambia elimina i chunk vecchi e carica i nuovi

python -m app.sync_qdrant --limit 5

# Ricerca
python -m app.search_documents "Comunicazioni relative alla TARI"
python -m app.search_documents "Problemi nella ricezione di una comunicazione commerciale"
python -m app.search_documents "Richieste di documentazione" --top-k 10

# Chat
python -m app.ask_pec "Quali comunicazioni riguardano dei test?"
python -m app.ask_pec "Riasumi comunicazioni riguardano dei test" 

# Rcerca prefiltrata da postgres
Filtra con Postgres e poi va diretto su qdrant
python -m app.search_filtered "Comunicazioni relative a test" --year 2023
python -m app.search_filtered "Ricevute di consegna" --from-email comunicazioni@pec.staff.aruba.it
python -m app.search_filtered "Documentazione contrattuale" --document-type attachment

# Collegamento delle fonti citate dall'llm con riferimenti a documenti in sql
python -m app.test_citations "Riassumi le comunicazioni relative a test"

# Verifica dimensione archivio
$archive = "C:\Users\Samue\Downloads\pec"

$metadata = @(Get-ChildItem $archive -Recurse -File -Filter "metadata.json")
$pdf = @(Get-ChildItem $archive -Recurse -File -Filter "*.pdf")
$docx = @(Get-ChildItem $archive -Recurse -File -Filter "*.docx")
$xml = @(Get-ChildItem $archive -Recurse -File -Filter "*.xml")
$p7s = @(Get-ChildItem $archive -Recurse -File -Filter "*.p7s")

Write-Host "=== INVENTARIO ARCHIVIO PEC ==="
Write-Host "PEC:" $metadata.Count
Write-Host "PDF:" $pdf.Count
Write-Host "DOCX:" $docx.Count
Write-Host "XML:" $xml.Count
Write-Host "P7S:" $p7s.Count

$all = @($metadata) + @($pdf) + @($docx) + @($xml) + @($p7s)
$totalBytes = ($all | Measure-Object -Property Length -Sum).Sum

Write-Host "Dimensione file censiti (MB):" ([math]::Round($totalBytes / 1MB, 2))

# Tipo di ricerca completa
ricerca semantica, ricerca lessicale e filtri/corrispondenze esatte.

# Reset ambiente
1. Postgres
docker exec pec-postgres psql `
  -v ON_ERROR_STOP=1 `
  -U pec_user `
  -d pec_intelligence `
  -c "TRUNCATE TABLE qdrant_sync, documents, pec_attachments, pec_recipients, pec_messages RESTART IDENTITY CASCADE;"

2. Qdrant
python -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333'); names=['pec_documents','pec_documents_v2']; [(c.delete_collection(n),print('Eliminata:',n)) for n in names if c.collection_exists(n)]"

3. Verifica postgres (dovrebbe essere tutto 0)
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT 'pec_messages' AS tabella, COUNT(*) FROM pec_messages UNION ALL SELECT 'pec_attachments', COUNT(*) FROM pec_attachments UNION ALL SELECT 'documents', COUNT(*) FROM documents UNION ALL SELECT 'pec_recipients', COUNT(*) FROM pec_recipients UNION ALL SELECT 'qdrant_sync', COUNT(*) FROM qdrant_sync;"

4. Verifica qdrant (dovrebbe essere [])
python -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333'); print([x.name for x in c.get_collections().collections])"

# Normalizzazione testo
Andiamo a pulirel'html contenuto nei message.md
python -m pip install beautifulsoup4

test con specifico messaggio
python -m app.normalize_markdown "C:\Users\Samue\Downloads\pec\2024\opec21023.20240122180203.02557.84.1.51@pec.aruba.it\message.md"

# Test indicizzazione specifica pec
python -m app.import_pec "C:\Users\Samue\Downloads\pec\2024\opec21023.20240122180203.02557.84.1.51@pec.aruba.it"

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT d.id, d.document_type, LENGTH(d.extracted_text) AS original_chars, LENGTH(d.normalized_text) AS normalized_chars, d.normalization_version FROM documents d WHERE d.document_type = 'message';"

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT id, extracted_text <> normalized_text AS testo_modificato, normalized_text IS NOT NULL AS normalizzazione_presente FROM documents WHERE document_type = 'message';"

# Importazione archivio

1. Importazione in postgres
python -m app.import_pec $archive

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT COUNT(*) AS totale_pec FROM pec_messages;"

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT COUNT(*) AS totale_pdf FROM pec_attachments WHERE LOWER(saved_filename) LIKE '%.pdf';"

docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT COUNT(*) AS totale, COUNT(normalized_text) AS normalizzati, COUNT(*) FILTER (WHERE normalization_version = 'markdown-html-v1') AS versione_v1 FROM documents WHERE document_type = 'message';"

2. Estrazione con docling
Verifico quanti doc da lavorare
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT d.extraction_status, COUNT(*) AS totale FROM documents d JOIN pec_attachments a ON a.id = d.attachment_id WHERE LOWER(a.saved_filename) LIKE '%.pdf' GROUP BY d.extraction_status ORDER BY d.extraction_status;"

Importa
python -m app.extract_attachments --limit 10

Verifica stato estrazione
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT d.extraction_status, COUNT(*) AS totale FROM documents d JOIN pec_attachments a ON a.id = d.attachment_id WHERE LOWER(a.saved_filename) LIKE '%.pdf' GROUP BY d.extraction_status ORDER BY d.extraction_status;"

Verifica pdf con test0
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT COUNT(*) AS pdf_completati_con_testo FROM documents d JOIN pec_attachments a ON a.id = d.attachment_id WHERE LOWER(a.saved_filename) LIKE '%.pdf' AND d.extraction_status = 'completed' AND LENGTH(TRIM(d.extracted_text)) > 0;"

Verifica errori
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT a.saved_filename, d.extraction_status, a.processing_status FROM documents d JOIN pec_attachments a ON a.id = d.attachment_id WHERE LOWER(a.saved_filename) LIKE '%.pdf' AND d.extraction_status <> 'completed' ORDER BY a.saved_filename;"

Verifichiamo i documenti prima dell'indicizzazione
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT document_type, COUNT(*) AS totale FROM documents WHERE extraction_status = 'completed' AND LENGTH(TRIM(CASE WHEN document_type = 'message' THEN COALESCE(normalized_text, extracted_text) ELSE extracted_text END)) > 0 GROUP BY document_type ORDER BY document_type;"

Verifica nuova funzione
python -c "from app.sync_qdrant import connect_db, load_documents; c=connect_db(); rows=load_documents(c); c.close(); print('Documenti:',len(rows)); print('Tipi:',{t:sum(1 for r in rows if r[4]==t) for t in set(r[4] for r in rows)})"

Indicizziamo 5 documenti
python -m app.sync_qdrant --limit 5

Indicizziamo tutto
python -m app.sync_qdrant --limit 100

Verifichiamo stato su postgres (dovrebbero essere tutti completed)
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT sync_status, COUNT(*) AS totale FROM qdrant_sync WHERE collection_name = 'pec_documents_v2' GROUP BY sync_status ORDER BY sync_status;"

Verificiamo numero punti in qdrant
python -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333'); print('Punti Qdrant:', c.count('pec_documents_v2', exact=True).count)"

Test idempotenza (deve elaborare 0 documenti)
python -m app.sync_qdrant --limit 100

Verifica provenienza chunks
python -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333'); p,_=c.scroll('pec_documents_v2',limit=3,with_payload=True,with_vectors=False); [(print('Documento:',x.payload.get('document_id'),'PEC:',x.payload.get('pec_id'),'Tipo:',x.payload.get('document_type'),'Allegato:',x.payload.get('filename'))) for x in p]"

Verifica che siano rappresenati tutti i documenti

@'
from qdrant_client import QdrantClient

client = QdrantClient(url="http://localhost:6333")

document_ids = set()
total_points = 0
offset = None

while True:
    points, offset = client.scroll(
        collection_name="pec_documents_v2",
        limit=100,
        offset=offset,
        with_payload=True,
        with_vectors=False,
    )

    for point in points:
        total_points += 1
        doc_id = (point.payload or {}).get("document_id")
        if doc_id is not None:
            document_ids.add(str(doc_id))

    if offset is None:
        break

print("Punti Qdrant:", total_points)
print("Documenti distinti:", len(document_ids))
print("Documenti attesi:", 76)
'@ | python -

# Test con archivio indicizzato
Ricerca tari
python -m app.ask_pec "Quali comunicazioni riguardano la TARI?" --top-k 10

Ricostruzione pratica
python -m app.ask_pec "Ricostruisci cronologicamente le comunicazioni relative alla TARI, indicando richieste, risposte, date e riferimenti ai documenti. Distingui i fatti documentati dalle deduzioni e segnala eventuali informazioni mancanti." --top-k 15

Ricerca con riferimento preciso
python -m app.ask_pec "Quali comunicazioni e documenti fanno riferimento al protocollo U240100002489?" --top-k 10

Informazioni assenti
python -m app.ask_pec "Qual è la data esatta in cui è stato effettivamente pagato l'avviso TARI del secondo semestre 2023?" --top-k 10

Verifica delle citazioni
python -m app.test_citations "Ricostruisci cronologicamente le comunicazioni relative alla TARI, indicando richieste, risposte e date." --top-k 15

# Programma di diagnostica
python -m app.diagnose_citations

# Allineamento client qdrant
1. backup collezioni

$collection = "pec_documents_v2"

$response = Invoke-RestMethod `
    -Method Post `
    -Uri "http://localhost:6333/collections/$collection/snapshots"

$response.result

2. Coio su win
New-Item -ItemType Directory -Force .\backups\qdrant


$snapshotName = $response.result.name

$destination = Join-Path `
    (Resolve-Path .\backups\qdrant).Path `
    $snapshotName

Invoke-WebRequest `
    -Uri "http://localhost:6333/collections/pec_documents_v2/snapshots/$snapshotName" `
    -OutFile $destination

Write-Host "Backup salvato in: $destination"

3. Verifica bck
Get-Item $destination |
    Select-Object Name, Length, LastWriteTime

4. Verifico che qdrant contenga i dati
python -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333'); print('Punti:', c.count('pec_documents_v2', exact=True).count)"

5. Controllo versioni
python -m pip show qdrant-client llama-index-vector-stores-qdrant
python -m pip check

6. Upgrade
Spengo qdrant
docker compose stop qdrant
Creo cartella per bck disco
New-Item -ItemType Directory -Force .\backups\qdrant-volume
Individuo nome storage
docker inspect pec-qdrant --format "{{range .Mounts}}{{println .Name .Destination}}{{end}}"
Copio il volume

$volume = "pec-intelligence_qdrant_data"

$backupPath = (Resolve-Path .\backups\qdrant-volume).Path

docker run --rm `
  -v "${volume}:/source:ro" `
  -v "${backupPath}:/backup" `
  alpine:3.20 `
  tar -czf /backup/qdrant-before-upgrade.tar.gz -C /source .

Verifica
Get-Item .\backups\qdrant-volume\qdrant-before-upgrade.tar.gz |
    Select-Object Name, Length

Scarico immagine nuova
docker pull qdrant/qdrant:v1.13.6

Aggiorna versione su docker-compose

Verifica compose
docker compose config --quiet

Avvia qdrant aggiornato
docker compose up -d --no-deps qdrant

Verifica versione
Invoke-RestMethod http://localhost:6333/

Verifica punti qdran rimasti ugiuali
$result = Invoke-RestMethod `
    -Method Post `
    -Uri "http://localhost:6333/collections/pec_documents_v2/points/count" `
    -ContentType "application/json" `
    -Body '{"exact":true}'

Write-Host "Punti Qdrant:" $result.result.count

Procediamo con versione successiva
docker pull qdrant/qdrant:v1.14.1
docker image inspect qdrant/qdrant:v1.14.1 --format "{{.RepoTags}}"
Aggiorna versione in compose e veriifca compose
docker compose config --quiet
docker compose up -d --no-deps qdrant

Questo doppio passaggio è stato necessario perché qdrant indica di aggiornare passando per tutte le minor

Verifica versione (1.14.1)
Invoke-RestMethod http://localhost:6333/

Verifica punti (180)
$result = Invoke-RestMethod `
    -Method Post `
    -Uri "http://localhost:6333/collections/pec_documents_v2/points/count" `
    -ContentType "application/json" `
    -Body '{"exact":true}'

Write-Host "Punti Qdrant:" $result.result.count

Verfica stato collezione (1536 corrispondente alla dimensione dell'embedding)
$result = Invoke-RestMethod `
    http://localhost:6333/collections/pec_documents_v2

Write-Host "Stato:" $result.result.status
Write-Host "Dimensione vettori:" $result.result.config.params.vectors.size

Test funzionale
python -m app.search_documents "Comunicazioni relative alla TARI" --top-k 3

Verifica 1.15.5
docker pull qdrant/qdrant:v1.15.5
docker image inspect qdrant/qdrant:v1.15.5 --format "{{.RepoTags}}"
Aggiorna compose
docker compose config --quiet
docker compose up -d --no-deps qdrant
Invoke-RestMethod http://localhost:6333/

$result = Invoke-RestMethod `
    -Uri "http://localhost:6333/collections/pec_documents_v2"

Write-Host "Stato:" $result.result.status
Write-Host "Dimensione vettori:" $result.result.config.params.vectors.size

$result = Invoke-RestMethod `
    -Method Post `
    -Uri "http://localhost:6333/collections/pec_documents_v2/points/count" `
    -ContentType "application/json" `
    -Body '{"exact":true}'

Write-Host "Punti Qdrant:" $result.result.count

python -m app.search_documents "Comunicazioni relative alla TARI" --top-k 3

# Implementazione sparse bm25
python -m pip install fastembed

python -m app.test_sparse

Installare fastembed porta al downgrade di hugginggace-hub la cui versione aggiornata serve a transformer.
Con questo comando verifichiamo le dipendenze reali di fastembedded e transformsers
python -c "from importlib.metadata import requires; packages=['fastembed','transformers']; [(print('\n'+p),print('\n'.join(r for r in (requires(p) or []) if 'huggingface' in r.lower()))) for p in packages]"

Otteniamo
fastembed
huggingface-hub>=0.20,<2.0

transformers
huggingface-hub<3.0,>=2.4.0

e lanciando python -m pip check otteniamo
transformers 5.27.0 has requirement huggingface-hub<3.0,>=2.4.0, but you have huggingface-hub 1.33.0.

Quindi significa che non abbiamo una versione comune a cui possiammo appoggiarci.

Per andare avanti disinstalliamo fastembed (python -m pip uninstall fastembed -y) e facciamo tutto in un nuovo
venv in cui installiamo fastembed

python -m venv .venv-sparse
.\.venv-sparse\Scripts\python.exe -m pip install fastembed==0.9.1
.\.venv-sparse\Scripts\python.exe -m pip check
.\.venv-sparse\Scripts\python.exe -c "from fastembed import SparseTextEmbedding; print('FastEmbed OK')"

Eseguiamo il bm25 nel nuovo env
.\.venv-sparse\Scripts\python.exe -m app.test_sparse

Evitiamo di creare due endpoint http, uno princiale e uno per esporre FastEmbed. Utilizziamo invece una chiamata subprocess: il processo principale invia al processo con FastEmbed un json con l'elenco dei testi. Il subprocess restituirà indici e pesi numerici il tutto attraverso standard input/output.

Nota importante: BM25 non funziona come gli embedding semantici quindi per ottenere il ranking corretto bisogna mantenere coerenti tokenizzazione e statistiche del corpus fra indicizzazione e interrogazione.

La configurazione sparse di Qdrant dovrà inoltre essere compatibile con i pesi prodotti da FastEmbed, non è sufficiente salvare indici e valori arbitrari ma per BM25 dobiamo verificare anche la gestione delle statistiche IDF e dei modificatori nella versione server.

Per non invalidare il passato creiamo una nuova collection (cfr file setup_hybrid_qdrant.py)

python -m app.setup_hybrid_qdrant

Verifichiamo con
$r = Invoke-RestMethod `
    http://localhost:6333/collections/pec_documents_hybrid

$r.result.config.params | ConvertTo-Json -Depth 10

Ci aspettiamo di vedere vector.size = 1536 e sparse_vector.sparse.modifier = idf

Check sul numero di punti
python -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333'); print('Hybrid:',c.count('pec_documents_hybrid',exact=True).count); print('Baseline:',c.count('pec_documents_v2',exact=True).count)"

Che deve restituire Hybrid: 0 e Baseline: 180

# Invocazione di FastEmbed
sparse_worker.py leggerà da stdin e risponderà su stdout

In questa prima versione carichiamo il modello ad ogni esecuzione, in futuro lo terremo persistente in memoria per maggiore performance.

sparse_bridge.py è il ponte fra i due processi.

Per evitare di chiamare nuovamente l'llm di embedding con test_hybrid_ingestion.py copiamo 5 embedding già generati. Ci serve per test.

Testiamo con python -m app.test_hybrid_ingestion --limit 5

Ultimo test

@'
from qdrant_client import QdrantClient

client = QdrantClient(url="http://localhost:6333")

points, _ = client.scroll(
    collection_name="pec_documents_hybrid",
    limit=1,
    with_payload=True,
    with_vectors=True,
)

if not points:
    raise RuntimeError("Nessun punto trovato")

point = points[0]

print("Point ID:", point.id)
print("Vettori:", list(point.vector.keys()))
print("Dimensione dense:", len(point.vector["dense"]))
print("Termini sparse:", len(point.vector["sparse"].indices))
print("PEC ID presente:", bool(point.payload.get("pec_id")))
print("Ref doc ID presente:", bool(point.payload.get("ref_doc_id")))
'@ | python -

Dove ci aspettiamo
Vettori: ['dense', 'sparse']
Dimensione dense: 1536
Termini sparse: ...
PEC ID presente: True
Ref doc ID presente: True

Popolamento completo con populate_hybrid.py (python -m app.populate_hybrid --batch-size 20). Lo script è idempotente.

Verifichiamo le collezioni con
python -c "from qdrant_client import QdrantClient; c=QdrantClient(url='http://localhost:6333'); print('Baseline:',c.count('pec_documents_v2',exact=True).count); print('Hybrid:',c.count('pec_documents_hybrid',exact=True).count)"

che deve restituire Baseline = Hybrid = 180

Verifichiamo anche che glu UUID corrispondano

@'
from qdrant_client import QdrantClient

client = QdrantClient(url="http://localhost:6333")

def get_ids(collection):
    ids = set()
    offset = None

    while True:
        points, offset = client.scroll(
            collection_name=collection,
            limit=100,
            offset=offset,
            with_payload=False,
            with_vectors=False,
        )

        ids.update(str(point.id) for point in points)

        if offset is None:
            break

    return ids

baseline = get_ids("pec_documents_v2")
hybrid = get_ids("pec_documents_hybrid")

print("Baseline:", len(baseline))
print("Hybrid:", len(hybrid))
print("UUID mancanti:", len(baseline - hybrid))
print("UUID aggiuntivi:", len(hybrid - baseline))
'@ | python -

Da cui ci aspettiamo
Baseline: 180
Hybrid: 180
UUID mancanti: 0
UUID aggiuntivi: 0

# Ricerca ibrida
Abbiamo:
- Dense con Embedding per trovare documenti semanticamente correlati
- Sparse con FastEmbed 25 per trovare corrispondenze lessicali
- Hybrid con Qdrant RRF per combinare le due classifiche

Lo facciamo con compare_retrieval.py

Facciamo tre test:
1. Ricerca semantica (vogliamo vedere se Dense e Hybrid recuperano comunicazioni TARI anche quando la domanda non contiene TARI) python -m app.compare_retrieval "Problemi relativi al pagamento della tassa sui rifiuti" --top-k 5

2. Ricerca per protocollo esatto (qui ci interessa la sparse, vogliamo vedere se il docmento che contiene il protocollo compare in alto) python -m app.compare_retrieval "U240100002489" --top-k 5

3. Ricostruzione di una pratica (cerchiamo informazioni relative alla stessa vicenda) python -m app.compare_retrieval "Richiesta di copia conforme del bollettino TARI e risposta dell'ente" --top-k 10

4. Argomento differente (verifica che il retrieval distingue correttamente le comunicazioni tari da quelle elettriche) python -m app.compare_retrieval "Richiesta di allaccio del contatore elettrico" --top-k 5

# Implementazione retrieval
Facciamo in tre step.

## Step 1 - Ricerca esatta con PotgreSQL - Identificazione tramite protocolli e codici

Cerchiamo nei testi indicizzabili e nei campi oggetto.

Modulo di riferimento: search_exact.py

E' importante perché possiamo individuae i documenti che hanno letteralmente il valore cercato. Con l'ibrida andimo invece a ricercar risultati pertinenti.

Questo tipo di ricerca è perfetta per query come "Trova tutte le comunicazioni relative al potocollo XXXX". 

La versione attuale utilizza ILIKE, si potrà poi ottimizzare con indici pg_trgm

### Test
Per specifico protocollo: python -m app.search_exact "U240100002489"
Per codice utenza: python -m app.search_exact "0011986406" (è utile verificare che gli 0 iniziali vengano preservati)
Per riferimento inesistente: python -m app.search_exact "PROTOCOLLO-INVENTATO-999999" (non deve tornare documenti)

## Step 2 - Retrieval unificato - Fusione di risultati PostgreSQL e Qdrant
Unifichiamo la ricerca precisa PostgreSQL con la Qdrant hybrid (semantica dense + b25 + fusione RRF) e provenienza (ogni risultato mantiene id pec, doc postgresql e uuid chunk).

Modulo di riferimento: unified_retrieval.py

Non utilizziamo l'LLM per estrarre le info cercate ma delle regole deterministiche.

Le corrispondenze esatte hanno la priorità, Qdrant completa i risultati con documenti semanticamente correlati. Evito di sommare gli score PostgreSQL e Qdrant perché non sono confrontabili. Alla fine deduplico i risultati a livello documento PostgreSQL mantenendo il riferimento al chunk Qdrant quando disponibile.

Questa implementazione porta quindi a due limiti importanti: il ricoscimento dei codici è basato su regole, di conseguenza non può individuare tutti i codici immaginabili; considera solo una evidenza per documento (perché deduplichiamo) non ideale per casi di ricostruzione delle pratiche perché in presenza di documenti lunghi le informazioni importanti potrebbero essere sparpagliate in più chunk.

Premessi i limiti, aiuta a rispondere a queste domande:

| Domanda |	PostgreSQL |	Qdrant
| «Comunicazioni relative alla TARI» |	Nessun identificativo rilevato |	Hybrid
| «Protocollo U240100002489» |	Ricerca esatta del codice |	Hybrid
| «Utenza 0011986406» |	Ricerca esatta del codice |	Hybrid
| «Problemi con il contatore» |	Nessun identificativo rilevato |	Hybrid

Test
- Protocollo esatto: python -m app.unified_retrieval "Trova le comunicazioni relative al protocollo U240100002489" --top-k 10 (ci aspettiamo che quelli con corrispondenza esatta stiano in cima)
- Ricerca semantica: python -m app.unified_retrieval "Quali problemi sono stati segnalati nella gestione della tassa sui rifiuti?" --top-k 10 (tutto dovrebbe provenire dalla ricerca ibrida)
- Codice inesistente: python -m app.unified_retrieval "Trova la pratica U999999999999" --top-k 10 (potrebbero uscire documenti da hybrid ma sicuramente non dovrebbero esserci documenti exact perché il codice non esiste)

## Step 3 - RAG con citazioni verificate - Risposte basare sul retrieval unificato
Abbiamo PostgreSQL per le ricerche esatte; Qdrant Hybrd per Dense + BM25 + RRF; pec-chat che genera le risposte con OpenAI; Postgres e Qdrant che certificano le evidenze citate.

Una corrispondenza semantica non deve mai essere presentata come prova dell'esistenza di un protocollo o di un codice.

Quindi due regole fondamentali:
1. Con una query esatta su PostgreSQL che non restituisce risultati il sistema lo deve dichiarare. Può comunque tornare documenti semanticamente simili ma questi non costituiscono evidenza dell'esistenza della pratica.
2. La citazione è sempre verificabile quindi una fonte deve essere associata ad un documento PostgreSQL esistente  se proviene da Qdrant, ad un UUID valido.

Modulo di riferimento: ask_unified.py

E' importante evidenziare tre livelli di controllo:
| Livello |	Controllo |	Stato
| 1 | — Esistenza |	Documento PostgreSQL e PEC corrispondono |	Implementato
| 2 | — Provenienza |	UUID Qdrant e documento sorgente corrispondono |	Implementato
| 3 | — Correttezza fattuale |	La fonte sostiene davvero ogni affermazione |	Non ancora implementato

Per i risultati exact, il programma verifica anche che l'identificativo sia presente letteralmente nel testo o nell'oggetto.

Per i risultati hybrid, verifica che il chunk appartenga effettivamente al documento PostgreSQL indicato.

Le citazioni [F1] sono controllate rispetto alle fonti disponibili.

Limite importante: per ora non stiamo rieseguendo tutti i controlli su percorsi e hash dei file originali implementati nello Step 6.2. Questo test introduce la tracciabilità unificata; nel consolidamento successivo riutilizzeremo anche quei controlli.

Un'altra limitazione: il recupero exact è attualmente limitato ai primi 100 documenti per identificativo. Il sistema quindi non può ancora garantire l'esaustività di una ricerca su archivi più grandi.

Test
1. Protocollo esistente: python -m app.ask_unified "Riassumi le comunicazioni relative al protocollo U240100002489" --top-k 10 (ci aspettiamo che la risposta utilizzi le corrispondenze esatte)
2. Ricostruzione tari: python -m app.ask_unified "Ricostruisci cronologicamente le comunicazioni relative alla TARI, distinguendo gli enti e indicando richieste, risposte e documenti" --top-k 15 (ci aspettiamo che non confonda la pratica del comune di roma (iscrizione) con quella di monterotondo (recesso))
3. Protocollo inesistent: python -m app.ask_unified "Trova la pratica U999999999999" --top-k 10 (ci si aspetta che non produca ricostruzioni inventate basate su pec semanticamente simili).

Se la domanda contiene più identificativi la versione attuale considera sufficienti corrispondenze per almeno uno di essi. Non verifica che tutti gli identificativi siano presenti nè che appartengano alla stessa pratica.

Inoltre i risultati PstgreSQL sono documenti completi mentre i Qdrant sono chunks quindi il contesto potrebbe contenere più testo del necessario. Nel prossimo step potremo migliorare la selezione delle evidenze.

# Introduciamo estrazione entità ed eventi
Per ora estraiamo, in seguito collegheremo fra loro per costruire il knowledge graph.

Modulo di riferimento: extraction_schema.py. Ci consente di modellare le classi per rappresentare entità, eventi e documenti

Modulo di riferimento per l'estrazione delle entità con Open AI: extract_entities.py. Ci offre lo strumento per estrarre dal testo oggetti Pydantic DocumentExtraction.

Per il primo test individuiamo l'id del messaggio relativo alla tari con
docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT d.id, d.document_type, p.subject FROM documents d JOIN pec_messages p ON p.id = d.pec_id WHERE d.document_type = 'message' AND p.subject ILIKE '%copie conformi documenti Ta.Ri.%' ORDER BY d.id;"

Nel mio caso: 7

Eseguo quindi python -m app.extract_entities --document-id 7

Aggiorno il db per creare le strutture in cui salvare i json delle estrazioni (necessario ora che siamo in fase di definizione): Get-Content .\db\005_document_extractions.sql -Raw |
    docker exec -i pec-postgres `
    psql -v ON_ERROR_STOP=1 -U pec_user -d pec_intelligence

Modulo di riferimento per il salvataggio delle estrazioni: persist_extraction.py
Tet con python -m app.persist_extraction --document-id 7

Se nell'estrazione si generano delle voci con needs_review potrebbe essere che l'LLM ha parafrasato o modificato il testo presente nel documento. In questo caso il verificatore lo segnala come non corrispondent. Per questi casi possiamo utilizzare un modulo simile a repair_extraction.py per impostare come valida la citazione (non è un modulo generico!! serve per sistemare la specifica anomalia riscontrata perché verificando il testo ho notato che non è identica ma simile al testo presente nel documento).
Lacio la riparazione con python -m app.repair_extraction --extraction-id 1 

Se mi segnala un errore, posso utilizzare la diagnostica con python -m app.diagnose_extraction --extraction-id 1

# Introduzione validazione semantica separata dall'estrazione
Serve per evitare situazioni del tipo: l'llm estrae come organizzazione "AMA SpA" e "AMA Roma", prese così potrebbero essere erroneamente associate a due entità diverse.

Cominciamo con regole deterinistiche, non tiriamo in ballo l'LLM.

Modulo di supporto: validate_semantics.py

Esecuzione con python -m app.validate_semantics --extraction-id 1

Agguingiamo una tabella extraction_revisions ed il moduilo revise_extraction.py che utilizziamo come primo tentativo di revisione. La tabella conterrà la storia delle revisioni. Il modulo non modifica i json originali.

Eseguiamo con python -m app.revise_extraction --extraction-id 1

Per risolvere i problemi di differenza fra organizzaioni (provocati ad esempio dal fatto che il modello li trova nel documento con due diciture diverse): estraiamo, facciamo entity resolution (confronto nomi, identificativi, contesto documentale), otteniamo una possibile equivalenza (da confermare, rifiutare o lasciare in sospeso); scritura dell'entità consolidata nel knowledge graph.

Creiamo per questo la tabella canonical_entities legata con n entity_mentions che rappresentano i valori estratti dai documenti. (script 007_entity_resolution.sql)

Cominciamo con l'importazione idempotente delle menzioni dalla revisione validata quindi il giro è: document_extraction (l'AI estrae entità dal documento) -> extracion_revisions (ultima revisione validata) -> entity_mentions (entità estratte, identificativi, evidenza, provenienza)

Modulo di supporto: import_entity_mentions.py da eseguire con python -m app.import_entity_mentions --extraction-id 1

Con generate_entity_candidates.py generiamo possibili candidati a fusione.

# Modellazione del knowledge graph
Al momento non introduciamo Neo4j, restiamo su PostgreSQL. Abbiamo tre livelli:
- Menzioni (entity_mentions, info estratte dai documenti)
- Identità (canonical_entities, soggetti e oggetti consolidati)
- Relazioni (graph_edges, collegamenti documentati fra nodi)

Creiamo le relazioni con 008_graph_edges.sql

# Generazione controllata delle prime relazioni
Popoliamo graph_edges creiamo solamente relazioni candidate supportate da evidenze documentali senza fusioni automatiche e senza OpenAI.

Modulo di riferimento: generate_graph_edges.py che lanciamo con python -m app.generate_graph_edges --extraction-id 1

# Relazioni documentali tipizzate
Introduciamo la relazione documento-menzione (script 009_document_graph_edges.sql)
Modulo di riferimento: generate_document_edges.py (python -m app.generate_document_edges --document-id 7)

# Validazione e promozione controllata delle relazioni del Knowledge Graph.
Per ogni arco:
1. Recuperiamo il documento originale e la menzione collegata.
2. Verifichiamo che documento, estrazione e revisione siano coerenti.
3. Controlliamo il valore della menzione contro il campo documentale appropriato.
4. Promuoviamo l'arco a verified soltanto se tutti i controlli passano.
5. In caso contrario lo lasciamo proposed, registrando il motivo.

Modulo di riferimento: verify_document_edges.py (testabile con python -m app.verify_document_edges --document-id 7)

Con questo modo semplice di verifica, possiamo affermare:
| Relazione verificata | Cosa possiamo affermare
| Mittente dichiarato | La PEC dichiara quell'indirizzo come mittente originale
| Destinatario | L'indirizzo compare nei destinatari
|Protocollo | Il codice compare nell'oggetto
|Utenza | Il numero compare con un riferimento esplicito all'utenza/conto
| Identificativo | Il codice compare nell'oggetto e nel testo

Non abbiamo ancora dimostrato la proprietà di un indirizzo PEC, la titolarità giuridica di un'utenza o l'equivalenza fra due organizzazioni.

Inoltre, lo stato verified riguarda la relazione e la sua evidenza, non la correttezza dell'intera pratica amministrativa.

# Lettura del grafo
L'esplorazione ci consente di rispondere a domande come "Quali soggetti, indirizzi, protocolli e utenze sono collegati alla PEC del documento 7? Quali evidenze giustificano ciascun collegamento?".

Non facciamo uso di LLM.

Modulo di riferimento: query_graph.py (python -m app.query_graph --document-id 7)

Il modulo controlla:
- L'arco appartenga al documento richiesto.
- La menzione appartenga alla stessa estrazione e revisione.
- L'hash del documento corrisponda al testo utilizzato per l'estrazione.
- L'evidenza sia presente e contenga il valore atteso.
- Il tipo di relazione sia coerente con quello registrato nell'evidenza.

Aggiungiamo il riconoscimento delle ricevute. Lo facciamo direttamente con le informazioni contenute nei file di pec.

Modulo di supporto pec_receipt_parser.py

# Linking ricevute
Con script 010_pec_receipt_links.sql censiamo le tabelle per memorizzare i riferimenti alle ricevute ed i link fra di esse.

Modulo di riferimento: link_pec_receipts.py (python -m app.link_pec_receipts --acceptance-id 175 --delivery-id 185)

# Prima ricostruzione cronologia senza uso dell'AI

Modulo build_case_timeline.py (python -m app.build_case_timeline --acceptance-id 175 --delivery-id 185 --response-id 7)

Corrisponde alla creazione della pratica: un contenitore di documenti ed eventi con un identificativo stabile e uno stato indipendente dalle PEC.

Creiamo tabelle di persistenza con 011_cases.sql

Modulo di riferimento per creazione pratica: create_case.py

Modulo di riferimento per interrogazione pratica: query_case.py

# Integrazione degli eventi amministrativi nella cronologia
Modulo di riferimento: query_case_events.py

# Costruzione della pipeline automatica
Garantiamo l'idempotenza di ogni fase con:

| Fase | Identificativo di lavoro | Condizione di riutilizzo |
| Importazione PEC | ID PEC | Metadati e contenuto invariati |
| Docling | ID documento + hash | File e versione estrattore invariati |
| Qdrant | ID documento + hash + versione indice | Vettori sincronizzati |
| Estrazione AI | ID documento + hash + versione schema/modello | Estrazione valida disponibile |
| Knowledge Graph | ID estrazione + revisione | Relazioni già elaborate |
| Pratiche | Chiave pratica + evidenze | Collegamenti già presenti |

Creiamo il registro della pipeline con 012_pipeline_jobs.sql in cui run rappresenta l'esecuzione complessiva della pipeline, un job rappresenta una singola operazione.

Modulo di riferimento: pipeline_registry.py

# Lettura daticert.xml per correlazione sicura
Modulo di riferimento: inspect_daticert.py

ci serve la libreria defusedxml (pip install defusedxml)

Invochiamo con due pec

$archive = "C:\Users\Samue\Downloads\pec"

python -m app.inspect_daticert --document-id 175 --archive-root $archive
python -m app.inspect_daticert --document-id 185 --archive-root $archive

Modulo partse daticert: daticert_parser.py

Dall'esecuzione di due daticert.xml relativi alla stessa pec ci aspettiamo:
- Documento 175: acceptance_receipt.
- Documento 185: delivery_receipt.
- Stesso original_message_id.
- Stesso rfc_message_id.
- Mittente e destinatari originali coincidenti.
- Date diverse, coerenti con accettazione e consegna.

Con lo script 013_pec_daticert_extractions.sql creiamo le strutture per conservare i daticert

Modulo di persistenza: persist_daticert.py

$archive = "C:\Users\Samue\Downloads\pec"
python -m app.persist_daticert --document-id 175 --archive-root $archive
python -m app.persist_daticert --document-id 185 --archive-root $archive

# Creazione orchestratore
Modulo di riferimento: pipeline_orchestrator.py
Il modulo utilizza internamente i lock di sessione postgresql

- Test dry-run (nessuna scrittura su postgresql e nessuna esecuzione): python -m app.pipeline_orchestrator --demo --dry-run (verifico che non abbia scritto con docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT COUNT(*) FROM pipeline_jobs WHERE stage = 'demo';")
- Test retry automatico: python -m app.pipeline_orchestrator --demo --max-attempts 3 (fallisce al primo e completa al secondo)
- Test di idempotenza tra run: python -m app.pipeline_orchestrator --demo --max-attempts 3 (deve dire che è già disponibile, verifico con docker exec pec-postgres psql -U pec_user -d pec_intelligence -c "SELECT id, run_id, stage, status, attempts, error_message FROM pipeline_jobs WHERE stage = 'demo' ORDER BY id;")