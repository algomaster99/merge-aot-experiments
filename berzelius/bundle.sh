#!/usr/bin/env bash
# Laptop: packs the five PRs' workloads, their CI profiles and the release JDK into DIR/aot-profile.tar.
# Usage: bash berzelius/bundle.sh DIR
set -euo pipefail
cd "$(dirname "$0")/.."
W=$(realpath -m "$1") REPO=$(git remote get-url origin)
I=$W/image
rm -rf "$I" && mkdir -p "$I/exp" "$W/dacapo"
[ -d "$W/jdk" ] || curl -fsSL "$(grep -o 'https://.*/jdk-aot.*\.tar\.gz' .github/workflows/portable-profile.yml)" | tar xz -C "$W"
export JAVA_HOME=$W/jdk PATH=$W/jdk/bin:$PATH
export MAVEN_ARGS="-Dmaven.repo.local=$W/m2"  # build.sh installs the forks; keep them out of ~/.m2

while read -r s branch d files; do
  [ -d "$W/$s" ] || git clone -q --depth 1 --shallow-submodules --recurse-submodules="$d" -b "$branch" "$REPO" "$W/$s"
  export DACAPO_DIR=$W/dacapo/$s
  [ "$s" = zxing ] || [ -d "$DACAPO_DIR" ] || python3 portable-profile/fetch_dacapo.py "$DACAPO_DIR" "$s" --max-mb 2000
  bash "$W/$s/$d/build.sh" </dev/null
  mkdir -p "$I/exp/$s"/{profiles,scratch,out}
  tar chf - -C "$W/$s/$d" workload.sh $files | tar xf - -C "$I/exp/$s"
  run=$(gh run list -b "$branch" -w "$s portable profile" -L 1 --json databaseId -q '.[0].databaseId')
  gh run download "$run" -n "$s-profile" -D "$I/exp/$s/profiles"
done <<'S'
zxing zxing-portable-profile-ci zxing-experiment zxing/javase/target/javase-3.5.2-jar-with-dependencies.jar dat
fop fop-invariance fop-dacapo build/dacapo-direct.jar dacapo
batik batik-invariance batik-dacapo dacapo-run dat
biojava biojava-invariance biojava-dacapo biojava/biojava-aa-prop/target/AAProperties-jar-with-dependencies.jar dat
h2 h2-invariance h2-dacapo build/h2-direct.jar build/dacapo
S

cp portable-profile/{time,diag}_workload.py berzelius/measure.sh "$I/exp/"
cp -r "$W/jdk" "$I/jdk"
# Ubuntu 22.04: the JDK needs its glibc, Berzelius (el8) is older. fop and batik need fonts.
docker build -q -t aot-profile -f - "$I" <<'D'
FROM ubuntu:22.04
RUN apt-get update && apt-get install -y --no-install-recommends python3-scipy fontconfig fonts-dejavu-core libfreetype6
COPY jdk /jdk
COPY exp /exp
D
docker save aot-profile -o "$W/aot-profile.tar"
