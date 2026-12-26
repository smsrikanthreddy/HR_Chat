#!/usr/bin/env bash
set -euo pipefail

# Delete old container image digests in Google Artifact Registry,
# keeping the newest N digests per image.

REGION="us-central1"
REPO=""
IMAGE=""
KEEP=1
DRY_RUN=false

usage() {
  cat <<EOF
Usage: $(basename "$0") --repo=REPO [--region=us-central1] [--image=IMAGE] [--keep=1] [--dry-run]

Options:
  --repo=REPO       Artifact Registry repository name (required)
  --region=REGION   GCP region (default: us-central1)
  --image=IMAGE     Optional single image name; if omitted, cleans all images in REPO
  --keep=N          Number of newest digests to keep per image (default: 1)
  --dry-run         Print digests that would be deleted without deleting them
EOF
  exit 1
}

for arg in "$@"; do
  case "$arg" in
    --region=*) REGION="${arg#*=}" ;;
    --repo=*) REPO="${arg#*=}" ;;
    --image=*) IMAGE="${arg#*=}" ;;
    --keep=*) KEEP="${arg#*=}" ;;
    --dry-run) DRY_RUN=true ;;
    -h|--help) usage ;;
    *) echo "Unknown argument: $arg"; usage ;;
  esac
done

if [[ -z "$REPO" ]]; then
  echo "Error: --repo is required."
  usage
fi

PROJECT_ID=$(gcloud config get-value project 2>/dev/null || true)
if [[ -z "$PROJECT_ID" ]]; then
  echo "Error: No active gcloud project. Run: gcloud config set project <PROJECT_ID>"
  exit 1
fi

BASE_PATH="${REGION}-docker.pkg.dev/${PROJECT_ID}/${REPO}"

IMAGES=()
if [[ -n "$IMAGE" ]]; then
  IMAGES=("${BASE_PATH}/${IMAGE}")
else
  while IFS= read -r line; do
    [[ -n "$line" ]] && IMAGES+=("$line")
  done < <(
    gcloud artifacts docker images list "$BASE_PATH" \
      --format="value(package)" 2>/dev/null | sort -u
  )
fi

if [[ ${#IMAGES[@]} -eq 0 ]]; then
  echo "No images found in ${BASE_PATH}."
  exit 0
fi

for img in "${IMAGES[@]}"; do
  echo "Checking ${img} (keeping newest ${KEEP} and any 'latest' tag)..."
  DIGESTS=()
  TAGS_LIST=()
  while IFS=$'\t' read -r ver tags; do
    [[ -n "$ver" ]] && DIGESTS+=("$ver") && TAGS_LIST+=("$tags")
  done < <(
    gcloud artifacts docker images list "$img" \
      --include-tags \
      --sort-by="~CREATE_TIME" \
      --format="value(version,tags)" 2>/dev/null
  )

  total=${#DIGESTS[@]}
  if (( total <= KEEP )); then
    echo "  Nothing to delete (${total} digest(s) found)."
    continue
  fi

  for (( i=KEEP; i<total; i++ )); do
    digest="${DIGESTS[$i]}"
    tags="${TAGS_LIST[$i]:-}"
    if [[ ",${tags}," == *",latest,"* ]]; then
      echo "  Skipping ${img}@${digest} (tagged 'latest')."
      continue
    fi
    target="${img}@${digest}"
    if [[ "$DRY_RUN" == true ]]; then
      echo "  [dry-run] Would delete ${target}"
    else
      echo "  Deleting ${target}..."
      gcloud artifacts docker images delete "$target" --delete-tags --quiet
    fi
  done
done
