.PHONY: pre_com
pre_com:
	echo "pre_com";

com_opts+=+v2k -Marchive=1024 -ntb_opts uvm-1.2 -sverilog +vcs+lic+wait -licqueue +vpi +libext+.v -lca -kdb -debug_access+all
com_opts+=-timescale=1ns/1ps -full64
com_opts+=+warn=noTFIPC +warn=noPCTI +warn=noPCTIO +notimingcheck +nospecify -assert enable_diag -assert enable_hier
com_opts+=-P ${VERDI_HOME}/share/PLI/VCS/LINUX64/novas.tab ${VERDI_HOME}/share/PLI/VCS/LINUX64/pli.a
com_opts+=+incdir+${UVM_HOME} ${UVM_HOME}/uvm_pkg.sv
com_opts+=-error=noMPD
com_opts+=-file ${HVL_TOP_PATH}/tb/base.f

com_opts+=-l /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/hvl_top_lib.com.log
com_opts+=-work hvl_top_lib

.PHONY: com
com:
	vlogan ${com_opts}

.PHONY: post_com
post_com:
	echo "post_com";ls;

.PHONY: com_chk
com_chk:
	/workspace1/Transcputing/DV/pub/script/exec/./qrun_logchk --rule /workspace1/Transcputing/DV/gale.yang/wd2_npu/wd2/verif/ut/demo/regress/build/default.com.chk.toml --check_file /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/hvl_top_lib.com.log --log /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/hvl_top_lib.com.chk.log --type 1

.PHONY: run
run: pre_com com post_com com_chk
