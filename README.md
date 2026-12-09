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