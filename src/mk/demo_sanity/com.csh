
rm -rf hvl_top_lib.com.chk.log
bsub -W 60 -Is -q DV -e lsf.err -J "$1"  make -f /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/hvl_top_lib.com.mk run
