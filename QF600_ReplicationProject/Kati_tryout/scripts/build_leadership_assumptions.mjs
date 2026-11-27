import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const root=path.resolve('Kati_tryout');
const work=path.join(root,'outputs/leadership_assumptions_limitations');
const build=path.join(work,'.build');
const skill='C:/Users/katiravan/.codex/plugins/cache/openai-primary-runtime/presentations/26.1026.10807/skills/presentations';
const modules=process.env.RUNTIME_NODE_MODULES;
const {Presentation,PresentationFile}=await import(pathToFileURL(path.join(modules,'@oai/artifact-tool/dist/artifact_tool.mjs')).href);
const {finalizePresentation}=await import(pathToFileURL(path.join(skill,'container_tools/artifact_tool_utils.mjs')).href);
await fs.mkdir(build,{recursive:true});await fs.mkdir(path.join(work,'deliverables'),{recursive:true});
const p=Presentation.create({slideSize:{width:1280,height:720}});
const ink='#1C304D',teal='#00868B',muted='#596777';
function text(s,t,x,y,w,h,size=24,color=ink,bold=false){
 const sh=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 sh.text=t;sh.text.style={fontSize:size,typeface:'Arial',color,bold,verticalAlignment:'top',insets:0,wrap:'square',autoFit:'none'};
}
function line(s,y){s.shapes.add({geometry:'rect',position:{left:55,top:y,width:1170,height:1},fill:'#DCE5EC',line:{fill:'none',width:0}})}
function slide(title,sub){const s=p.slides.add();s.background.fill='#FFFFFF';text(s,title,55,34,1170,64,44,ink,true);text(s,sub,55,108,1160,52,23,muted);return s;}
function row(s,i,name,body){const y=183+i*119;text(s,`Iteration ${i+1} (${['4.1','4.2','4.3'][i]})`,55,y,280,38,27,teal,true);text(s,name,55,y+42,275,55,21,muted);text(s,body,355,y,865,108,25);line(s,y+110);}
const s1=slide('Assumptions behind the three iterations','Each step changes how active positions are selected. All three share the same execution model.');
row(s1,0,'Market-anchored ML','The Market basket is the investable anchor. Historical risk estimates remain useful. A fixed active-risk penalty guides portfolio size. The initial 1% tracking-error target is not a binding limit.');
row(s1,1,'Executed validation','Historical net active utility helps select future settings. Simulated trades, costs and candidate holdings are a useful approximation of the portfolio that will actually be implemented.');
row(s1,2,'Simpler model selection','When validation scores are close, fewer features and stronger regularisation improve stability. A one-standard-error rule defines the eligible set. Six-month block resampling approximates uncertainty.');
text(s1,'Shared assumptions',55,560,1170,32,24,ink,true);
text(s1,'Signals are available before trading, coverage is comparable, and dollar-volume and investor-wealth units are consistent. Monthly execution and quadratic market impact adequately represent trading costs.',55,602,1160,76,24);
s1.speakerNotes.text=`Naming: user-facing Iteration 1 (4.1) means the original saved iteration_4 experiment. There is no separate fitted 4.1. Iteration 2 is saved iteration_4.2 and Iteration 3 is saved iteration_4.3. These are presentation labels only.
Iteration 1 uses a value-weighted same-basket Market with modelled costs and an ML active overlay. gamma_TE remains 174.1, calibrated before the test to a nominal 1% tracking-error target and not rescaled out of sample. Historical covariances and costs are estimates, not verified future truths.
Iteration 2 maximises annualised historical net active return minus gamma_TE/2 times gross-active variance. There are 1,414 candidate books with their own inherited holdings. Annual selection for year Y uses data through December Y-1. Realised selected-policy transitions are charged, but the shadow books do not begin from every later selected-policy state.
Iteration 3 uses 2,000 paired circular six-month-block resamples, recomputing utility, and admits candidates within one bootstrap SE of the best. Tie-breaking favours fewer features, stronger ridge, then smaller RFF variance. This is a declared stability heuristic, not proof that simpler models will outperform or a multiple-testing correction.
Shared assumptions concern input information availability, coverage, dollar-volume/wealth consistency, estimated risks and quadratic execution impact. Numerical reconstruction does not validate every upstream vendor datum or establish live capacity.
Sources relative to Kati_tryout: docs/ITERATION_4_SUBSTAGES.md; configs/us_high_cap_substages.json; configs/kati_base.yaml; scripts/jkmp/portfolio/accounting.py; outputs/iteration_4.3/us_large/independent_verification.json.`;
const s2=slide('Limitations and implications for leadership','Results support further validation. They do not yet establish a deployable source of persistent alpha.');
row(s2,0,'Market exposure drives the gain','The gain versus Base largely restores market exposure. Net return still trails Market by 1.85 basis points a year. Better performance than Base does not establish incremental alpha.');
row(s2,1,'Limited incremental evidence','Net return improves by only 0.22 basis points a year. Bootstrap support for better Sharpe is 66.88% versus Iteration 1. Validation does not fully capture future portfolio-switch transitions.');
row(s2,2,'Stability involves trade-offs','Net return improves by 6.29 basis points a year, with 53.17% support for better Sharpe versus Iteration 2. Lower active risk does not guarantee higher total-portfolio utility.');
text(s2,'Shared limits',55,551,1170,30,23,ink,true);
text(s2,'Only 72 months (2020–2025) in one US large-cap universe, repeatedly inspected. Financing, stock-borrow and management fees are omitted. VIX re-costing uses fixed trades and does not establish live capacity.',55,589,1170,62,21);
text(s2,'Completed: past-only selection, execution/cost reconstruction and paired bootstrap.\nPending: fresh holdout, full upstream data/units audit and investor-size/impact sensitivity.',55,661,1170,47,18,teal,true);
s2.speakerNotes.text=`Comparisons use saved January 2020 through December 2025 results, 72 months. Annual returns are arithmetic net excess returns. One basis point is 0.01 percentage point.
Iteration 1 original 4: net active return versus same-basket cost-bearing Market is -1.8526 bp/year. Its strong bootstrap support versus Base (99.63%) is not evidence of net alpha versus Market. The change in mandate and market exposure matters.
Iteration 2 original 4.2: annual net excess return increases by about 0.2171 bp versus Iteration 1. Paired block-bootstrap support for a higher net Sharpe is 66.88%. Iteration 3 original 4.3 improves by about 6.2867 bp versus Iteration 2, with 53.17% support for higher net Sharpe. These support figures are not conventional p-values and do not estimate probabilities of future superiority. No 80% retention gate applies to Iterations 2 and 3.
At absolute gamma=10, Iteration 3 has lower absolute utility than Iteration 2 even though its net return and Sharpe are slightly higher. Its one-SE heuristic does not correct for selection across 1,414 candidates. This is a further limitation on claims of robustness.
Completed evidence: independent_verification.json reports PASS on 7,765 checks, with execution/cost and annual choices reconstructed independently. Macro verification reports exact stock-order cost reconstruction for all three saved portfolios. Paired P(test) and one-SE uncertainty calculations have been completed. Do not present paired uncertainty work as wholly proposed.
Remaining validation: the completed numerical checks do not certify complete upstream vendor publication timing, historical coverage, or dollar-volume unit provenance. A full data audit, sensitivity to investor wealth and price-impact functional form, and financing/borrow implementation are still needed. A VIX-scaled re-costing diagnostic was completed, but keeps historical trades and gross returns fixed, uses retrospective normalisation, and is not a capacity or forced-liquidation test. No independent unseen holdout is configured. These limits justify further controlled validation before capital deployment, not rejection of the model as incorrectly coded.
Sources relative to Kati_tryout: outputs/iteration_4_substages_summary/performance_comparison.csv; outputs/iteration_4_substages_summary/active_performance.csv; outputs/economic_analysis_slides/evidence.json; outputs/iteration_4.3/us_large/independent_verification.json; outputs/macro_iterations_4_4.2_4.3/verification.json; outputs/macro_iterations_4_4.2_4.3/METHODS.md; docs/ITERATION_4_SUBSTAGES.md; configs/us_large/base.yaml.`;
const candidate=path.join(build,'candidate.pptx');
await(await PresentationFile.exportPptx(p)).save(candidate);
const opts={workspaceDir:work,candidatePath:candidate,finalPath:path.join(work,'deliverables/Leadership_Assumptions_and_Limitations.pptx'),explicitTotalSlideCount:2,pythonExecutable:'C:/Users/katiravan/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe',integrityValidatorPath:path.join(skill,'container_tools/inspect_presentation_package_integrity.py'),layoutValidatorPath:path.join(skill,'container_tools/inspect_presentation_layout_geometry.py'),layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-heading-fit'],requiredNativeTableOwnerSlides:[],requiredNativeChartOwnerSlides:[],fontPolicy:{basis:'design',families:['Arial']},verifyArtifactToolImport:true,receiptPath:path.join(build,'validation.json')};
const result=await finalizePresentation(opts);console.log(JSON.stringify({final:result.finalPath,findings:result.presentationLayout.finding_count}));
