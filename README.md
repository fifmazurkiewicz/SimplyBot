# SimplyBot - Inteligentny Chatbot RAG

[![Python](https://img.shields.io/badge/Python-3.12-blue.svg)](https://python.org)
[![LangChain](https://img.shields.io/badge/LangChain-0.1.16+-green.svg)](https://langchain.com)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.104.1+-red.svg)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

SimplyBot to zaawansowany chatbot wykorzystujący technologię **RAG (Retrieval-Augmented Generation)**, który łączy w sobie potęgę modeli językowych z możliwością wyszukiwania i analizy dokumentów.

> **Przebudowa w toku** (branch `rebuild/bank-voicebot`): SimplyBot staje się
> bankowym voicebotem (Track A: bot-core + Ragger + mock-bank). Cel i decyzje:
> [docs/vision.md](docs/vision.md), plan: [docs/roadmap.md](docs/roadmap.md).
> Opis poniżej dotyczy starego prototypu w `legacy/simplybot/` i zostanie
> przepisany w MIG-08.

## 🚀 Szybki Start

```bash
uv sync
uv run --package bot-core  uvicorn bot_core.main:app  --reload --port 8000
uv run --package mock-bank uvicorn mock_bank.main:app --reload --port 8001
```

Szczegóły: [docs/installation.md](docs/installation.md),
[docs/development.md](docs/development.md).

## 📚 Dokumentacja

### Uruchomienie dokumentacji lokalnie

```bash
# Instalacja zależności dokumentacji (zwykłe `uv sync` je usuwa — wtedy powtórz z --group docs)
uv sync --group docs

# Serwer dokumentacji na 8010 (8000 zajmuje bot-core)
uv run mkdocs serve -a 127.0.0.1:8010
```

### Budowanie dokumentacji

```bash
uv run mkdocs build   # wynik w site/ (ignorowany przez git)
```

Wdrożenie dokumentacji (GitHub Pages) opiszemy przy MIG-08.

## 🏗️ Architektura

```mermaid
graph TD
    A[Użytkownik] --> B[Streamlit UI]
    A --> C[FastAPI]
    B --> D[LLM Service]
    C --> D
    D --> E[Vector Store]
    D --> F[Document Processor]
    D --> G[Audio Service]
    E --> H[Qdrant]
    F --> I[PDF/DOCX/TXT]
    G --> J[ElevenLabs]
```

## 🔧 Funkcjonalności

- **Przetwarzanie dokumentów** - PDF, DOCX, TXT
- **Wyszukiwanie semantyczne** - szybkie znajdowanie odpowiednich informacji
- **Konwersacja kontekstowa** - pamięć rozmowy i kontekst
- **Interfejs webowy** - intuicyjny UI w Streamlit
- **API REST** - pełne API do integracji
- **Synteza mowy** - konwersacja głosowa z ElevenLabs

## 📋 Wymagania

- Python 3.12 (przez uv)
- OpenAI API Key
- Qdrant (lokalnie lub w chmurze)
- ElevenLabs API Key (opcjonalnie)

## 🛠️ Technologie

- **LangChain** - Framework do budowania aplikacji AI
- **OpenAI GPT** - Model językowy do generowania odpowiedzi
- **Qdrant** - Baza danych wektorowa
- **ElevenLabs** - Synteza mowy
- **FastAPI** - Szybkie API REST
- **Streamlit** - Interfejs webowy

## 📖 Dokumentacja Online

Pełna dokumentacja dostępna jest pod adresem: [https://your-username.github.io/SimplyBot/](https://your-username.github.io/SimplyBot/)

### Sekcje dokumentacji:

- **[Wprowadzenie](https://your-username.github.io/SimplyBot/)** - O projekcie i funkcjonalnościach
- **[Architektura](https://your-username.github.io/SimplyBot/architecture/)** - Diagram i komponenty systemu
- **[Instalacja](https://your-username.github.io/SimplyBot/installation/)** - Wymagania i konfiguracja
- **[Użycie](https://your-username.github.io/SimplyBot/usage/)** - Jak korzystać z aplikacji

## 🤝 Współpraca

Zachęcamy do współpracy przy rozwoju projektu!

1. **Fork** repozytorium
2. **Utwórz branch** dla nowej funkcji (`git checkout -b feature/amazing-feature`)
3. **Commit** zmiany (`git commit -m 'Add amazing feature'`)
4. **Push** do branch (`git push origin feature/amazing-feature`)
5. **Otwórz Pull Request**

## 📄 Licencja

Projekt jest dostępny na licencji MIT. Szczegóły znajdziesz w pliku [LICENSE](LICENSE).

## 🆘 Wsparcie

- 📖 [Dokumentacja](https://your-username.github.io/SimplyBot/)
- 🐛 [GitHub Issues](https://github.com/your-username/SimplyBot/issues)
- 💬 [Discord](https://discord.gg/your-discord)
- 📧 [Email](mailto:your.email@example.com)

## ⭐ Gwiazdki

Jeśli projekt Ci się podoba, rozważ postawienie gwiazdki! ⭐

---

**SimplyBot** - Twój inteligentny asystent do analizy dokumentów i konwersacji AI.