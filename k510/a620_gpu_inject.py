import os

NEW_FUNC = r"""def k7_r132_gpufix(root):
    # K7 r132: A620/A623 BCM bandwidth table (cmd-db addresses) + active CN0/DDR vote.
    hfi = "drivers/gpu/drm/msm/adreno/a6xx_hfi.c"

    edit(root, hfi,
         '#include "a6xx_gpu.h"\n',
         '#include "a6xx_gpu.h"\n#include <soc/qcom/cmd-db.h>\n')

    old = r'''	if (adreno_is_a618(adreno_gpu))
		a618_build_bw_table(&msg);
	else if (adreno_is_a640(adreno_gpu))
'''
    new = r'''	if (adreno_is_a620(adreno_gpu)) {
		u32 sh0 = cmd_db_read_addr("SH0");
		u32 mc0 = cmd_db_read_addr("MC0");
		u32 acv = cmd_db_read_addr("ACV");
		u32 cn0 = cmd_db_read_addr("CN0");
		int lv;

		if (!sh0 || !mc0 || !acv || !cn0) {
			dev_err(gmu->dev,
				"K7GPU: r132 cmd-db BCM missing sh0=%x mc0=%x acv=%x cn0=%x\n",
				sh0, mc0, acv, cn0);
			sh0 = sh0 ? sh0 : 0x50000;
			mc0 = mc0 ? mc0 : 0x50004;
			acv = acv ? acv : 0x5007c;
			cn0 = cn0 ? cn0 : 0x500a4;
		}
		dev_err(gmu->dev,
			"K7GPU: r132 bcm sh0=%x mc0=%x acv=%x cn0=%x\n",
			sh0, mc0, acv, cn0);

		/* Level 0: off.  Level 1: active DDR/ACV + CN0 path on. */
		msg.bw_level_num = 2;
		msg.ddr_cmds_num = 3;
		msg.ddr_wait_bitmask = 0x01;
		msg.ddr_cmds_addrs[0] = sh0;
		msg.ddr_cmds_addrs[1] = mc0;
		msg.ddr_cmds_addrs[2] = acv;
		for (lv = 0; lv < 2; lv++) {
			msg.ddr_cmds_data[lv][0] = lv ? 0x60010000 : 0x40000000;
			msg.ddr_cmds_data[lv][1] = lv ? 0x60010000 : 0x40000000;
			msg.ddr_cmds_data[lv][2] = lv ? 0x60000008 : 0x40000000;
		}

		msg.cnoc_cmds_num = 1;
		msg.cnoc_wait_bitmask = 0x01;
		msg.cnoc_cmds_addrs[0] = cn0;
		msg.cnoc_cmds_data[0][0] = 0x40000000;
		msg.cnoc_cmds_data[1][0] = 0x60000001;
	} else if (adreno_is_a618(adreno_gpu))
		a618_build_bw_table(&msg);
	else if (adreno_is_a640(adreno_gpu))
'''
    edit(root, hfi, old, new)

    old = r'''int a6xx_hfi_set_freq(struct a6xx_gmu *gmu, int index)
{
	struct a6xx_hfi_gx_bw_perf_vote_cmd msg = { 0 };

	msg.ack_type = 1; /* blocking */
	msg.freq = index;
	msg.bw = 0; /* TODO: bus scaling */
'''
    new = r'''int a6xx_hfi_set_freq(struct a6xx_gmu *gmu, int index)
{
	struct a6xx_gpu *a6xx_gpu = container_of(gmu, struct a6xx_gpu, gmu);
	struct adreno_gpu *adreno_gpu = &a6xx_gpu->base;
	struct a6xx_hfi_gx_bw_perf_vote_cmd msg = { 0 };

	msg.ack_type = 1; /* blocking */
	msg.freq = index;
	msg.bw = (adreno_is_a620(adreno_gpu) && index > 0) ? 1 : 0;
'''
    edit(root, hfi, old, new)
"""

p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "apply.py")
s = open(p, encoding="utf-8", errors="surrogateescape").read()

call_anchor = "    k7_r131_gpufix(root)\n"
assert s.count(call_anchor) == 1, "r131 call anchor missing"

if "def k7_r132_gpufix(root):" not in s:
    end_anchor = 'if __name__ == "__main__":\n'
    assert s.count(end_anchor) == 1, "end anchor missing"
    s = s.replace(end_anchor, NEW_FUNC + "\n" + end_anchor, 1)
    print("a620_gpu_inject r132 function injected")

s = s.replace("    k7_r132_gpufix(root)\n", "")
s = s.replace(call_anchor, call_anchor + "    k7_r132_gpufix(root)\n", 1)
print("a620_gpu_inject r132 call order fixed")

open(p, "w", encoding="utf-8", errors="surrogateescape").write(s)
