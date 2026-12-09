package Lcctrl;

import ConfigReg::*;
import RegIf::*;
import LcState::*;
import LcctrlRegs::*;

typedef struct {
  Bool rmaEnable;
} LcctrlCfg deriving (Bits, Eq);

interface LcctrlIfc#(numeric type aw, numeric type dw, numeric type tokens);
  interface RegIf#(aw, dw) regs;
  (* always_ready *) method Bool irq;
endinterface

module mkLcctrl#(LcctrlCfg cfg)(LcctrlIfc#(aw, dw, tokens))
    provisos (Mul#(TDiv#(dw, 8), 8, dw), Add#(_a, 8, aw), Add#(_w0, 32, dw));

  LcctrlRegsIfc#(aw, dw) r <- mkLcctrlRegs;
  Integer nTok = valueOf(tokens);
  Bit#(16) nt16 = fromInteger(nTok);

  Reg#(Bit#(4)) stateR <- mkConfigReg(0);
  Reg#(Bool)    okR    <- mkConfigReg(False);
  Reg#(Bool)    errR   <- mkConfigReg(False);

  Reg#(Bool)    cmdP[2] <- mkCReg(2, False);

  (* no_implicit_conditions, fire_when_enabled *)
  rule drive_regs;
    let en = lcEnables(stateR);
    r.arch_id_in(32'h0600_0085);
    r.cap_in({ 15'b0, pack(cfg.rmaEnable), nt16 });
    r.version_in(32'h0001_0000);
    r.sts_in({ 24'b0, pack(errR), pack(okR), pack(tpl_2(en)), pack(tpl_1(en)), stateR });
  endrule

  rule step_lc (cmdP[0]);
    cmdP[0] <= False;
    Bit#(4) nxt = r.target_state[3:0];
    Bool validTrans = isValidLcTransition(cfg.rmaEnable, stateR, nxt);
    Bool tokOk = (r.token_in == lcExpectedToken(nxt));
    if (validTrans && tokOk) begin
      stateR <= nxt;
      okR    <= True;
      errR   <= False;
    end else begin
      okR  <= False;
      errR <= True;
    end
  endrule

  interface RegIf regs;
    method ActionValue#(RegRsp#(dw)) access(RegReq#(aw, dw) req);
      Bit#(8) a = truncate(req.addr);
      if (req.write && r.ctrl[0] == 1'b1) begin
        Bit#(32) v = truncate(req.wdata);
        if (a == 8'h0C && v[0] == 1'b1) cmdP[1] <= True;
      end
      let rsp <- r.regs.access(req);
      return rsp;
    endmethod
  endinterface

  method Bool irq = errR && (r.ctrl[1] == 1'b1);
endmodule

endpackage
