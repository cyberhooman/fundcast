# every case on several periods in one queue: JOBS=6 bash research/all_periods.sh tag period:mode ... (no list = all cases on the four known periods)
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1; tag=$1; shift
A="split:0 split:1 samemodel:0 samemodel:1 samemodel:2 attacks:1 attacks:0 attacks:2 single coast field"
[ $# = 0 ] && set -- $(for m in $A; do for p in recent older third fourth; do echo $p,$m; done; done)
[ "$1" = one ] && set -- $(for m in $A; do echo $2,$m; done)
run() { v=${1%%@*}; [ "$v" != "$1" ] && export BEAT=$v; set -- ${1#*@} $2; p=${1%%,*}; m=${1#*,}; case $p in recent) f=funding150;; *) f=funding_$p;; esac
  python research/feed_rule.py $m data/$f.json > data/x_$2${BEAT:-}_${p}_${m/:/}.txt 2>&1; }
export -f run; printf '%s\n' "$@" | xargs -P ${JOBS:-6} -I{} bash -c 'run {} '$tag
echo done; grep -l Traceback data/x_${tag}_*.txt; grep -hE "^[0-9]+ s$" data/x_${tag}_*.txt | sort -n | tail -1
