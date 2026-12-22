#!/usr/bin/env bash
# Git's documented /dev/urandom fallback supports this host's older libc.
set -eu
prefix=/home/zhengliang01/NaturePaper_PINN_ST_envs/git_2_54_0_20261015_r2
archive=/home/zhengliang01/NaturePaper_PINN_ST_envs/git_2_54_0_20261015_stage_r1/git-2.54.0.tar.xz
source_repo=/home/zhengliang01/NaturePaper_PINN_ST_runs/t1_outer_525263e_stage/source
test ! -e "$prefix"
test -s "$archive"
mkdir "$prefix"
mkdir "$prefix/build" "$prefix/bin"
tar -xJf "$archive" -C "$prefix/build"
cd "$prefix/build/git-2.54.0"
make -j8 CSPRNG_METHOD=urandom NO_CURL=YesPlease NO_EXPAT=YesPlease NO_GETTEXT=YesPlease NO_TCLTK=YesPlease NO_PERL=YesPlease NO_PYTHON=YesPlease git
install -m755 git "$prefix/bin/git"
"$prefix/bin/git" --version
"$prefix/bin/git" -C "$source_repo" rev-parse HEAD
"$prefix/bin/git" -C "$source_repo" status --porcelain
