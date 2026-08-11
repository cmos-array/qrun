
.PHONY: run_verdi
run_verdi:
	@touch /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/run_verdi;    echo "#! /usr/bin/csh" > /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/run_verdi;    echo "bsub -Is -q DV verdi -ssf /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/simv -dbdir -preTitle tc_base &" >> /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/run_verdi;    chmod 777 /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/run_verdi

.PHONY: pre_sim_opts
pre_sim_opts:
	echo "pre_sim";

sim_opts+=+DUMP +vcs+lic+wait
sim_opts+=+fsdb+skip_cell_instance=0
sim_opts+=+vcs+initreg+random
sim_opts+=-assert maxfail=10000 -assert nopostproc

sim_opts+=-ucli -i /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/sim.do
sim_opts+=+ntb_random_seed=689792
sim_opts+=+UVM_TESTNAME=tc_base
sim_opts+=-l /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/sim.log

cov_opts+=-cm line+cond+tgl+fsm+branch+assert
cov_opts+=-cm_dir /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/cov.vdb
cov_opts+=-cm_log /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/cov.log
cov_opts+=-cm_test demo_smoke_test


.PHONY: sim
sim:
	/workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/simv ${sim_opts} ${cov_opts}

.PHONY: post_sim_opts
post_sim_opts:
	echo "post_sim";

.PHONY: sim_chk
sim_chk:
	/workspace1/Transcputing/DV/pub/script/exec/./qrun_logchk --rule /workspace1/Transcputing/DV/gale.yang/wd2_npu/wd2/verif/ut/demo/regress/build/default.sim.chk.toml --check_file /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/sim.log --log /workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo/demo_2026_08_10__14_27_29/demo_sanity/demo_smoke_test/sim.chk.log --type 3

.PHONY: run
run: pre_sim_opts run_verdi sim post_sim_opts sim_chk
