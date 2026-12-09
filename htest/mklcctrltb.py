"""Lcctrl behavioral testbench: RAW->TEST->PROD->SCRAP monotonic flow, bad token rejection, SCRAP lock."""
import json
import pathlib
import sys

out = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
out.mkdir(parents=True, exist_ok=True)
cfg = json.loads(sys.argv[2]) if len(sys.argv) > 2 else {}
label = cfg.get("label", "")
k = cfg.get("knobs") or {}
tok = int(k.get("tokens", 4))
rma = bool(k.get("rmaEnable", True))

(out / f"Lcctrl{label}Tb.bsv").write_text(f'''package Lcctrl{label}Tb;

import ConfigReg::*;
import RegIf::*;
import Lcctrl::*;

(* synthesize *)
module mkLcctrl{label}Tb(Empty);
  LcctrlIfc#(8, 32, {tok}) dut <- mkLcctrl(LcctrlCfg {{ rmaEnable: {str(rma).title()} }});
  Reg#(Bit#(8)) step <- mkConfigReg(0);
  Reg#(Bool) bad <- mkConfigReg(False);
  Reg#(Bool) irqObs <- mkConfigReg(False);
  Reg#(Bit#(16)) wdCyc <- mkConfigReg(0);

  rule watchdog;
    wdCyc <= wdCyc + 1;
    if (wdCyc > 500) begin $display("FAIL TIMEOUT LcctrlTb"); $finish(1); end
  endrule

  rule obs_irq;
    irqObs <= dut.irq;
  endrule

  rule run;
    Bool failNow = False;
    case (step)
      0: noAction;
      1: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h00, write: True, wdata: 32'h3, wstrb: 4'hF }});
      end
      2: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h1, wstrb: 4'hF }}); // TEST
      end
      3: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'hDEAD_BEEF, wstrb: 4'hF }}); // bad token
      end
      4: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      7: begin
        let st <- dut.regs.access(RegReq {{ addr: 8'h10, write: False, wdata: 0, wstrb: 4'hF }});
        if (!irqObs || st.rdata[3:0] != 4'd0 || st.rdata[7] != 1'b1) begin $display("FAIL bad tok st=%08h", st.rdata); failNow = True; end
      end
      8: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h5A5A_0001, wstrb: 4'hF }}); // good token -> TEST
      end
      9: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      12: begin
        let st <- dut.regs.access(RegReq {{ addr: 8'h10, write: False, wdata: 0, wstrb: 4'hF }});
        if (st.rdata[3:0] != 4'd1 || st.rdata[5:4] != 2'b11) begin $display("FAIL TEST st=%08h", st.rdata); failNow = True; end
      end
      13: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h5, wstrb: 4'hF }}); // SCRAP
      end
      14: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h5A5A_0005, wstrb: 4'hF }});
      end
      15: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      18: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h04, write: True, wdata: 32'h1, wstrb: 4'hF }}); // try revert SCRAP->TEST
      end
      19: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h08, write: True, wdata: 32'h5A5A_0001, wstrb: 4'hF }});
      end
      20: begin
        let _ <- dut.regs.access(RegReq {{ addr: 8'h0C, write: True, wdata: 32'h1, wstrb: 4'hF }});
      end
      23: begin
        let st <- dut.regs.access(RegReq {{ addr: 8'h10, write: False, wdata: 0, wstrb: 4'hF }});
        if (st.rdata[3:0] != 4'd5 || st.rdata[5:4] != 2'b00 || st.rdata[7] != 1'b1) begin
          $display("FAIL SCRAP lock st=%08h", st.rdata); failNow = True;
        end
      end
      default: if (step >= 25) begin
        if (bad || failNow) $finish(1);
        else begin $display("PASS LcctrlTb"); $finish(0); end
      end
    endcase
    if (failNow) bad <= True;
    step <= step + 1;
  endrule
endmodule

endpackage
''', encoding="utf-8", newline="\n")
