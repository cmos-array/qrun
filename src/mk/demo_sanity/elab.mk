.PHONY: pre_elab_opts
pre_elab_opts:
	echo "pre_elab";

elab_opts+=-j8 -lca -kdb +vcs+lic+wait -full64
elab_opts+=-parallelcomp
elab_opts+=-pcmakeprof
elab_opts+=${VCS_HOME}/etc/uvm/dpi/uvm_dpi.cc -CFLAGS -DVCS
elab_opts+=+plusarg_save
elab_opts+=-timescale=1ns/1ps
elab_opts+=-debug_access+all -debug_region=cell+lib+encrypt

elab_opts+=-top harness
elab_opts+=-l /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/elab.log
elab_opts+=-o simv

cov_opts+=-cm line+cond+tgl+fsm+branch+assert
cov_opts+=-cm_dir /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/cov.vdb
cov_opts+=-cm_log /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/cov.log

.PHONY: elab
elab:
	vcs ${elab_opts} ${cov_opts}

.PHONY: post_elab_opts
post_elab_opts:
	echo "post_elab_opts";

.PHONY: elab_chk
elab_chk:
	/workspace1/Transcputing/DV/pub/script/exec/./qrun_logchk --rule /workspace1/Transcputing/DV/gale.yang/wd2_npu/wd2/verif/ut/demo/regress/build/default.elab.chk.toml --check_file /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/elab.log --log /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/elab.chk.log --type 2

.PHONY: run
run: pre_elab_opts elab post_elab_opts elab_chk
