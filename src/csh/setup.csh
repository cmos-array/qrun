setenv PROJ_PATH "/workspace1/Transcputing/DV/gale.yang/wd2_npu/wd2"
setenv WORK_PATH "/workspace1/Transcputing/DV/gale.yang/wd2_npu/work/demo"
setenv PROJECT wd2_npu_dv
module load Gvim/9.0
module load Cmake/3.22.4
module load Gcc/9.2.0
module load Git/2.39
module load Python/3.12.8
module load Bcompare/4.4.7
module load vcs/V-2023.12-SP2-3
module load verdi/V-2023.12-SP2-3
module load LibreOffice/7.6.7
module load FreedomStudio/4.18.0.2021-11-3
setenv TOP_NAME demo
setenv HDL_TOP_PATH ${PROJ_PATH}/rtl
setenv HVL_TOP_PATH ${PROJ_PATH}/verif/ut/${TOP_NAME}
setenv COMMON_CLOCK_AGENTS_PATH ${PROJ_PATH}/verif/common/clk_agent
setenv COMMON_RESET_AGENTS_PATH ${PROJ_PATH}/verif/common/reset_agent
setenv UVM_HOME /tools/Synopsys/vcs/vU-2023.03-SP2-9_W/etc/uvm-1.2
setenv DESIGNWARE_HOME /tools/Synopsys/vip1
setenv DESIGNWARE_INCDIR /tools/Synopsys/vip1
setenv VERDI_HOME /tools/Synopsys/verdi/vU-2023.03-SP2-9_W
setenv NOVAS_HOME /tools/Synopsys/verdi/vU-2023.03-SP2-9_W
setenv FLEXLM_DIAGNOSTICS 1,2,3
setenv LSF_CHECK_FREQ 1
setenv HVL_COMMON_PATH ${PROJ_PATH}/verif/common
setenv UVMC_HOME $HVL_COMMON_PATH/uvmc-2.3.3
setenv MODEL_PATH ${PROJ_PATH}/mdl
module load binutils/2.35.2
alias go "cd ${PROJ_PATH}"
alias gov "cd ${HVL_TOP_PATH}"
alias god "cd ${HDL_TOP_PATH}"
alias gow "cd ${WORK_PATH}"
