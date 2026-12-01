# Refine one preserved routed checkpoint without changing RTL or the clock.
if {$argc != 1} {error "Pass the completed source run directory"}
set source_run [file normalize [lindex $argv 0]]
set log [open [file join $source_run vivado.log] r]
set original_log [read $log]
close $log
if {![regexp -line {^V3_IMPLEMENTATION_COMPLETE part=(\S+) period=(\S+) directive=(\S+) A_ROWS=0 HASH_OUT_LUTRAM=([01]) MAC_USE_DSP=0} $original_log _ part period directive hash_out_lutram]} {
    error "Source must be a completed soft-MAC run"
}
if {[file exists rtl_snapshot]} {error "Use a fresh output directory"}
file copy [file join $source_run rtl_snapshot] rtl_snapshot
foreach name {inst.bin uinst.bin mem0.hex mem1.hex image.json} {
    file copy [file join $source_run $name] $name
}
open_checkpoint [file join $source_run routed.dcp]
phys_opt_design -directive AggressiveExplore
route_design -directive Explore
report_utilization -file utilization_route.rpt
report_utilization -hierarchical -file utilization_hier_route.rpt
report_timing_summary -file timing_route.rpt
report_drc -file drc_route.rpt
write_checkpoint -force routed.dcp
puts "V3_IMPLEMENTATION_COMPLETE part=$part period=$period directive=$directive A_ROWS=0 HASH_OUT_LUTRAM=$hash_out_lutram MAC_USE_DSP=0 POST_ROUTE_PHYSOPT=AggressiveExplore"
