#!/bin/bash
# Full Pipeline

set -e
SRC_DIR="$(cd "$(dirname "$0")" && pwd)"

# Check API key
if [ -z "$OPENAI_API_KEY" ]; then
    echo "ERROR: Set OPENAI_API_KEY first"
    echo "  export OPENAI_API_KEY=\"your-key-here\""
    exit 1
fi

echo ""
echo "Data Collection"
cd "$SRC_DIR/data_collection"
python3 main.py

echo ""
echo "Curate Data"
cd "$SRC_DIR/data_collection"
python3 curate_data.py --input output/merged/all_data.json --output output/merged/all_data_curated.json

# echo ""
# echo "════════════════════════════════════════════════════"
# echo "  STEP 3: Fetch RateMyProfessors"
# echo "════════════════════════════════════════════════════"
# python3 fetch_rmp_and_merge.py --input output/merged/all_data_curated.json --output output/merged/all_data_curated.json

echo ""
echo "Copy Curated Data"
cp output/merged/all_data_curated.json output/merged/all_data.json

echo ""
echo "Build RAG Pipeline"
cd "$SRC_DIR/model"
python3 pipeline.py --build

echo ""
echo "Generate Test Set"
python3 generate_testset.py --mode both

echo ""
echo "Evaluate"
python3 pipeline.py --evaluate
python3 pipeline.py --robustness

echo ""
echo "Export Results to Excel"
python3 export_results.py

echo ""
echo "Demo:"
echo "python3 pipeline.py --chat"