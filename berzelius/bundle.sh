#!/usr/bin/env bash
# Laptop: packs the five PRs' workloads, their CI profiles and the release JDK into DIR/aot-profile.tar.
# Usage: bash berzelius/bundle.sh DIR
set -euo pipefail
cd "$(dirname "$0")/.."
W=$(realpath -m "$1") REPO=$(git remote get-url origin)
I=$W/bundle
rm -rf "$I" && mkdir -p "$I" "$W/dacapo"
[ -d "$W/jdk" ] || curl -fsSL "$(grep -o 'https://.*/jdk-aot.*\.tar\.gz' .github/workflows/portable-profile.yml)" | tar xz -C "$W" --exclude='*.debuginfo'
export JAVA_HOME=$W/jdk PATH=$W/jdk/bin:$PATH
export MAVEN_ARGS="-Dmaven.repo.local=$W/m2"  # build.sh installs the forks; keep them out of ~/.m2

while read -r s branch d files; do
  [ -d "$W/$s" ] || git clone -q --depth 1 --shallow-submodules --recurse-submodules="$d" -b "$branch" "$REPO" "$W/$s"
  export DACAPO_DIR=$W/dacapo/$s
  [ "$s" = zxing ] || [ -d "$DACAPO_DIR" ] || python3 portable-profile/fetch_dacapo.py "$DACAPO_DIR" "$s" --max-mb 2000
  bash "$W/$s/$d/build.sh" </dev/null
  mkdir -p "$I/$s"/{profiles,scratch,out}
  tar chf - -C "$W/$s/$d" workload.sh $files | tar xf - -C "$I/$s"
  run=$(gh run list -b "$branch" -w "$s portable profile" -L 1 --json databaseId -q '.[0].databaseId')
  gh run download "$run" -n "$s-profile" -D "$I/$s/profiles"
done <<'S'
zxing zxing-portable-profile-ci zxing-experiment zxing/javase/target/javase-3.5.2-jar-with-dependencies.jar dat
fop fop-invariance fop-dacapo build/dacapo-direct.jar dacapo
batik batik-invariance batik-dacapo dacapo-run dat
biojava biojava-invariance biojava-dacapo biojava/biojava-aa-prop/target/AAProperties-jar-with-dependencies.jar dat
h2 h2-invariance h2-dacapo build/h2-direct.jar build/dacapo
S

cp portable-profile/{time,diag}_workload.py "$I/"
cp -a "$W/jdk" "$I/jdk"  # -a: the JVM ignores its CDS archive if lib/modules has a new time stamp
cp -a "$(dirname "$(dirname "$(realpath "$(uv python find --managed-python 3.12)")")")" "$I/python"

# Berzelius (el8) has an older glibc than the JDK needs: ship this machine's, and fonts for fop and batik.
# job.sbatch links /tmp/aot-profile to the unpacked tar.
mkdir "$I/lib" "$I/fonts"
fontconfig=$(ldconfig -p | awk '/libfontconfig.so.1 .*x86-64/{print $NF; exit}')
cp -L "$fontconfig" /lib64/ld-linux-x86-64.so.2 \
  $(ldd "$fontconfig" "$I"/jdk/lib/{libjli,libfontmanager,server/libjvm}.so | awk '$3 ~ "^/lib|^/usr"{print $3}' | sort -u) "$I/lib/"
cp /usr/share/fonts/truetype/dejavu/*.ttf "$I/fonts/"
echo '<fontconfig><dir>/tmp/aot-profile/fonts</dir><cachedir>/tmp/aot-profile/fonts</cachedir></fontconfig>' > "$I/fonts.conf"
patchelf --set-interpreter /tmp/aot-profile/lib/ld-linux-x86-64.so.2 --force-rpath \
  --set-rpath '$ORIGIN/../lib:/tmp/aot-profile/lib' "$I/jdk/bin/java"
tar cf "$W/aot-profile.tar" -C "$I" .
