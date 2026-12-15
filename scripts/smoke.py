"""Verificación de punta a punta con el cliente MCP oficial y un proceso hijo."""
import anyio
import json
import os
from pathlib import Path
import tempfile
import shutil
import subprocess
import sys
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parents[1]
# Valores solo para comprobar matemáticas del simulador, no para fabricación.
LIMITS=dict(min_x=0,min_y=0,max_x=120,max_y=60,max_feed=300,max_s=10,rapid_feed=300,max_passes=2)
EXPECTED={
"get_system_info","get_lasergrbl_version","detect_serial_ports","get_machine_info","get_machine_status","get_machine_settings",
"import_svg","import_image","import_gcode","convert_image_to_grayscale","apply_dithering","resize_design","get_design_dimensions",
"create_job","set_engraving_parameters","set_cutting_parameters","set_material_profile","estimate_job_duration","calculate_material_usage",
"arrange_multiple_pieces","validate_gcode","check_work_area","simulate_job","prepare_job_for_operator","create_job_preview","export_gcode",
"open_job_in_lasergrbl","get_job_progress","get_job_status","get_error_log","get_job_history","request_job_pause","request_job_abort",
}

async def exercise():
    with tempfile.TemporaryDirectory(prefix="negociete-test-") as path:
        root=Path(path)
        shutil.copytree(ROOT/"examples",root/"inbox")
        (root/"inbox"/"bad.nc").write_text("M5\nG21\nG90\nG94\n$32=0\n", encoding="ascii")
        params = StdioServerParameters(command=sys.executable,args=["-m","negociete.server"],env={**os.environ,"NEGOCIETE_WORKSPACE":path,"NEGOCIETE_LASERGRBL_EXE":"","NEGOCIETE_LASERGRBL_REVIEW_CONFIG":""})
        with anyio.fail_after(30):
            async with stdio_client(params) as (rx,tx), ClientSession(rx,tx) as mcp:
                await mcp.initialize()
                assert {x.name for x in (await mcp.list_tools()).tools} == EXPECTED
                async def call(tool_name, expect_error=False, **args):
                    r=await mcp.call_tool(tool_name,args)
                    assert bool(r.isError)==expect_error, (tool_name,r)
                    return r.structuredContent or (json.loads(r.content[0].text) if not r.isError else None)
                si=await call("get_system_info")
                assert not si["hardware_access"] and not si["lasergrbl_open_available"]
                assert not (await call("open_job_in_lasergrbl",manifest_name="unconfigured.json"))["launch_requested"]
                for name in ("get_machine_info","get_machine_status","get_machine_settings","get_job_progress","request_job_pause","request_job_abort"):
                    assert not (await call(name))["available"]
                assert not (await call("get_lasergrbl_version"))["available"]
                assert not (await call("detect_serial_ports"))["ports_opened"]
                await call("import_svg",name="sample.svg")
                await call("import_image",name="sample.png")
                await call("get_design_dimensions",name="sample.svg")
                await call("convert_image_to_grayscale",name="sample.png")
                await call("apply_dithering",name="sample.png")
                await call("resize_design",name="sample.png",width_px=24,height_px=16)
                await call("import_svg",expect_error=True,name="../sample.svg")
                await call("import_gcode",name="sample-zero.nc")
                async def make(name,kind):
                    return (await call("create_job",name=name,kind=kind,limits=LIMITS,initial_x=0,initial_y=0))["job_id"]
                job = await make("sample-zero.nc","gcode")
                sim=await call("simulate_job",job_id=job)
                assert sim["distance_mm"]==34.828 and sim["powered_distance_mm"]==0 and not sim["physical_origin_verified"]
                assert (await call("estimate_job_duration",job_id=job))["ideal_seconds"]>0
                assert (await call("check_work_area",job_id=job))["within_declared_area"]
                assert (await call("validate_gcode",job_id=job))["valid_for_supported_subset"]
                previous=await call("get_job_status",job_id=job)
                assert previous["status"]=="draft_offline"
                a=await call("prepare_job_for_operator",job_id=job)
                b=await call("prepare_job_for_operator",job_id=job)
                assert a==b and not a["operator_approval"] and not a["physical_execution"]
                assert len(list((root/"outbox").glob("handoff-*.json")))==1
                assert (await call("get_job_status",job_id=job))["status"]=="offline_review_only"
                assert (root/a["gcode_review"]["file"]).suffix==".txt"
                assert (root/a["preview"]["file"]).is_file()
                local = root/"local.json"
                local.write_text(json.dumps({"limits":LIMITS,"initial_position_mm":[0,0]}))
                args = [sys.executable,"-m","negociete.operator_review","--workspace",path,
                        "--manifest",a["next_step"]["manifest_name"],"--config",str(local)]
                check=subprocess.run(args,capture_output=True,text=True,timeout=10)
                assert check.returncode==0, check.stderr
                assert not (root/"operator").exists()
                blocked=subprocess.run(args+["--export"],input="",capture_output=True,text=True,timeout=10)
                assert blocked.returncode==2 and "terminal interactiva" in blocked.stderr

                await call("create_job_preview",job_id=job)
                await call("export_gcode",job_id=job)
                bad=await make("bad.nc","gcode")
                await call("validate_gcode",expect_error=True,job_id=bad)
                svg=await make("sample.svg","svg")
                profile=await call("set_material_profile",job_id=svg,profile_filename="perfil-abedul-3mm.json")
                await call("simulate_job",expect_error=True,job_id=profile["job_id"])
                layout=await call("arrange_multiple_pieces",job_id=svg,columns=2,rows=1,gap_mm=2,x_mm=1,y_mm=2)
                assert (await call("calculate_material_usage",job_id=layout["job_id"]))["piece_count"]==2
                for tool in ("set_engraving_parameters","set_cutting_parameters"):
                    set_=await call(tool,job_id=layout["job_id"],parameters=dict(speed_mm_min=120,power_s=0,passes=1))
                    assert (await call("simulate_job",job_id=set_["job_id"]))["powered_distance_mm"]==0
                assert job in (await call("get_job_history"))["jobs"]
                assert len((await call("get_error_log"))["errors"])>=3

if __name__=="__main__":
    anyio.run(exercise)
    print("STDIO OK: 33 herramientas y flujo de revisión offline verificados.")
