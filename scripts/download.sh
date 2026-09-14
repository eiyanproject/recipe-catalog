#!/usr/bin/env bash
# Fetch the raw datasets. No account required for any of these -- Kaggle serves
# public datasets through its api/v1 path unauthenticated (the website UI still
# demands a login, so do not go through the browser).
set -euo pipefail

RAW="$(cd "$(dirname "$0")/.." && pwd)/data/raw"
mkdir -p "$RAW"

fetch() {
  local name="$1" url="$2"
  if [ -f "$RAW/$name" ]; then echo "have $name"; return; fi
  echo "fetching $name"
  curl -fL --retry 3 -o "$RAW/$name" "$url"
}

case "${1:-foodcom}" in
  all)
    bash "$0" foodcom
    bash "$0" usda
    ;;
  foodcom)
    fetch food-com.zip \
      "https://www.kaggle.com/api/v1/datasets/download/shuyangli94/food-com-recipes-and-user-interactions"
    # Only these two are needed; the PP_* files are ML-preprocessed subsets.
    unzip -o "$RAW/food-com.zip" RAW_recipes.csv RAW_interactions.csv -d "$RAW"
    echo "extracted. delete $RAW/food-com.zip once the ingest succeeds."
    ;;
  usda)
    fetch usda_sr_legacy.zip \
      "https://fdc.nal.usda.gov/fdc-datasets/FoodData_Central_sr_legacy_food_csv_2018-04.zip"
    ;;
  *)
    echo "usage: $0 [foodcom|usda|all]" >&2; exit 2 ;;
esac
