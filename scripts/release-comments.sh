#!/bin/bash
# Comments on the pull requests and issues a published release carries, with a link to it.
# Usage: scripts/release-comments.sh <tag> <commit>
#   Run by the Image workflow (.github/workflows/image.yml) once the release is published with its image,
#   so a comment never points at a draft. The release carries every commit since the newest published
#   release before it (a release whose image failed is still a draft, and its changes come with this one).
#   Each commit's merged pull request into main gets a comment, and so does each issue of this repository
#   the pull request closes. A hidden mark per tag keeps a run made again from commenting twice.
#   DRY_RUN=1 prints the comments instead of posting them. Needs gh, with GH_TOKEN, and the tags in git.
set -eu
set -o pipefail

[ $# = 2 ] || { echo "usage: $0 <tag> <commit>" >&2; exit 2; }
tag=$1
sha=$2
repo=${GITHUB_REPOSITORY:-$(gh repo view --json nameWithOwner --jq .nameWithOwner)}
grep -qxE 'v[0-9]+\.[0-9]+\.[0-9]+' <<< "$tag" || { echo "Not a release tag: $tag" >&2; exit 1; }

url=$(gh release view "$tag" --repo "$repo" --json url,isDraft --jq 'select(.isDraft | not) | .url')
[ -n "$url" ] || { echo "$tag is not published: no comments." >&2; exit 1; }

prev=$(gh release list --repo "$repo" --exclude-drafts --limit 100 --json tagName --jq '.[].tagName' \
	| grep -xE 'v[0-9]+\.[0-9]+\.[0-9]+' | grep -vxF "$tag" \
	| { cat; echo "$tag"; } | sort -V | grep -B1 -xF "$tag" | grep -vxF "$tag" || true)
[ -n "$prev" ] || { echo "No published release before $tag: no comments."; exit 0; }
echo "$tag ($url) carries $prev..$sha."

mark="<!-- release-comment:$tag -->"
posted=0
failed=0

comment() { # <number> <text>
	# Into a variable, not a pipe: grep -q would close it early, and a failed gh must stop the run, not
	# read as "no comment yet".
	bodies=$(gh api --paginate "repos/$repo/issues/$1/comments" --jq '.[].body')
	if grep -qF "$mark" <<< "$bodies"; then
		echo "#$1: already has the comment."
		return
	fi
	if [ "${DRY_RUN:-}" = 1 ]; then
		echo "#$1 (dry run): $2"
		return
	fi
	if gh api "repos/$repo/issues/$1/comments" -f body="$2

$mark" > /dev/null; then
		echo "#$1: commented."
		posted=$((posted + 1))
	else
		echo "::warning::Could not comment on #$1."
		failed=$((failed + 1))
	fi
}

prs=$(git rev-list "$prev..$sha" | while read -r c; do
	gh api "repos/$repo/commits/$c/pulls" \
		--jq '.[] | select(.merged_at != null and .base.ref == "main") | .number'
done | sort -nu)

for pr in $prs; do
	comment "$pr" "Released in [$tag]($url)."
	issues=$(gh pr view "$pr" --repo "$repo" --json closingIssuesReferences \
		--jq ".closingIssuesReferences[] | select((.repository.owner.login + \"/\" + .repository.name | ascii_downcase) == (\"$repo\" | ascii_downcase)) | .number")
	for issue in $issues; do
		comment "$issue" "Released in [$tag]($url), with #$pr."
	done
done

echo "$posted comments posted, $failed failed."
