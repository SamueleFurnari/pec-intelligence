1. Chiedere differenze con Azure AI Search e se questa nostra soluzione è più flessibile e offre prestazioni migliori
2. Deploy su Azure SaaS
3. Chat con framework free
4. Per i test generare dataset sintetico basato su documenti miei e del cliente. Geneare anche un set di domande e risposte attese
5. Misurazione con metriche standard
6. Ripetibilità
7. Documentazione (sarebbe interessante un pdf con tutti i passi seguiti per realizzare questa soluzione)
8. Aggiungere segnatura.xml, daticert.xml e capire come utilizzarli con l'AI
9. Nel salvataggio delle estrazioni entità il modulo repair_extraction modifica la riga del blob ma per una soluzione con requisiti di audit introdurremo una tabella di revisioni che conservi anche il valore precedente.
10. Per la versione stabile, per l'individuazione del legame ricevuta-pec, il parser dovrà leggere prioritariamente daticert.xml e gli EML originali, utilizzando il Markdown come supporto. Capire se conviene farlo fare allo scaricatore (secondo me corretto) o al parser python. Oggi interpreto con espressioni regolari.