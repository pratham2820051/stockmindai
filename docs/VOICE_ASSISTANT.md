# StockMind Copilot — Multilingual Voice AI

## Identity
- **Name**: StockMind Copilot
- **Tagline**: *Your AI-powered commerce intelligence partner.*
- **Languages**: English (`en`), Hindi (`hi`), Kannada (`kn`).

## Voice Pipeline
1. **Push-to-Talk Recording**: Browser `MediaRecorder` captures audio (`audio/webm`) and sends it to `POST /api/v1/copilot/transcribe`.
2. **Speech-to-Text**: Uses Groq Whisper (`whisper-large-v3-turbo`) when `GROQ_API_KEY` is configured; returns a clear `provider_unconfigured` notice if unset (never fabricating transcripts).
3. **Grounded Tool Calling**:
   - Approved tools: `get_sales_summary`, `get_top_products`, `get_bottom_products`, `get_category_performance`, `get_sales_trends`, `get_inventory_status`, `get_demand_forecast`, `get_return_statistics`, `get_reorder_recommendations`, `explain_reorder`, `run_inventory_simulation`.
   - Uses LLM function calling (`GROQ_API_KEY` / `OPENAI_API_KEY`) when configured, or the deterministic grounded local router otherwise.
4. **Speech Output**: Uses Browser `window.speechSynthesis` matching `en-IN`, `hi-IN`, or `kn-IN` voices, and explicitly informs the user if a matching OS voice is unavailable.
