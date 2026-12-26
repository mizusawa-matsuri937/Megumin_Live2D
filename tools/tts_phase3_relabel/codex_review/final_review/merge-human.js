  function mergeHuman(text) {
    const rows = text.trim().split(/\r?\n/).map(line => JSON.parse(line));
    if (rows.length !== baseRecords.length || new Set(rows.map(r=>r.uid)).size !== rows.length)
      throw Error("请使用二轮页面导出的完整 691 条 JSONL");
    const pending = {};
    let skipped=0;
    for (const r of rows) {
      const id=r.uid, old=priorReview[id], base=recordByUid.get(id);
      if (!base || r.transcript_ja!==base.transcript_ja || typeof r.verified!=="boolean" ||
          !EMOTIONS.some(e=>e.id===r.emotion) || !FLAVORS.some(f=>f[0]===r.flavor_hint) ||
          !INTENSITIES.includes(r.intensity) || !Array.isArray(r.flags) || !r.flags.length ||
          r.flags.some(x=>!FLAGS.includes(x)) || (r.flags.includes("ok") && r.flags.length>1) ||
          typeof r.neutral_anchor_candidate!=="boolean" || typeof r.instruct!=="string" || typeof r.reviewer_note!=="string")
        throw Error("二轮数据有误 "+id);
      const patch={};
      for (const key of Object.keys(old))
        if (JSON.stringify(old[key])!==JSON.stringify(r[key])) patch[key]=r[key];
      if (!Object.keys(patch).length) continue;
      if (overrides[id]) {skipped++;continue;}
      // A manual confirmation endorses the original combination of labels.
      if (patch.verified===true) {
        for(const key of ["emotion","flavor_hint","intensity","flags","neutral_anchor_candidate","instruct"]) patch[key]=r[key];
      } else if ("emotion" in patch || "flavor_hint" in patch || "instruct" in patch || patch.neutral_anchor_candidate) {
        for(const key of ["emotion","flavor_hint","neutral_anchor_candidate","instruct"]) patch[key]=r[key];
      }
      const merged={...roundTwo[id],...patch};
      if(merged.emotion!=="neutral" || merged.flavor_hint!=="default" || merged.flags.join()!=="ok" ||
         base.duration_s<3 || base.duration_s>6) patch.neutral_anchor_candidate=false;
      if(!("reviewer_note" in patch)) patch.reviewer_note="已合并二轮人工修改。三轮原建议："+roundTwo[id].reviewer_note;
      pending[id]=patch;
    }
    const count=Object.keys(pending).length;
    if(count && !confirm("合并 "+count+" 条人工修改？保留三轮已编辑记录，跳过冲突 "+skipped+" 条。")) return;
    Object.assign(overrides,pending);
    saveStorage();
    refreshAll(false);
    showToast("已合并 "+count+" 条，跳过冲突 "+skipped+" 条");
    return count;
  }
