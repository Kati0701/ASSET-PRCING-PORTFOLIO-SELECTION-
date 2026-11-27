import fs from 'node:fs/promises';
import path from 'node:path';
import {fileURLToPath,pathToFileURL} from 'node:url';

const ROOT=path.resolve(path.dirname(fileURLToPath(import.meta.url)),'..');
const WORK=path.join(ROOT,'outputs/economic_analysis_slides');
const BUILD=path.join(WORK,'.build');
const SKILL='C:/Users/katiravan/.codex/plugins/cache/openai-primary-runtime/presentations/26.1026.10807/skills/presentations';
const MODULES=process.env.RUNTIME_NODE_MODULES;
if(!MODULES)throw new Error('Set RUNTIME_NODE_MODULES to the bundled runtime node_modules');
const {Presentation,PresentationFile}=await import(pathToFileURL(path.join(MODULES,'@oai/artifact-tool/dist/artifact_tool.mjs')).href);
const {finalizePresentation,applyPresentationChartFont}=await import(pathToFileURL(path.join(SKILL,'container_tools/artifact_tool_utils.mjs')).href);
const E=JSON.parse(await fs.readFile(path.join(WORK,'evidence.json'),'utf8'));
await fs.mkdir(BUILD,{recursive:true});
await fs.mkdir(path.join(BUILD,'previews'),{recursive:true});
await fs.mkdir(path.join(WORK,'deliverables'),{recursive:true});
const P=Presentation.create({slideSize:{width:1280,height:720}});
const C={ink:'#18354B',teal:'#138B91',orange:'#D48236',purple:'#7755A5',muted:'#607483',light:'#E6EEF2',white:'#FFFFFF',red:'#B54135'};
const FONT='Arial';
const COLORS=[C.teal,C.orange,C.purple,'#667684'];
const tableOwners=[],chartOwners=[];
const f=(v,n=2)=>Number(v).toFixed(n);
const pct=(v,n=2)=>f(v*100,n)+'%';
const bp=(v,n=2)=>f(v*10000,n);
const stages=['4','4.2','4.3'];
const per=s=>E.performance.find(r=>r.strategy==='Iteration '+s);
const act=s=>E.active.find(r=>r.strategy==='Iteration '+s);
const reg=(dim,level,s)=>E.regimes.find(r=>r.dimension===dim&&r.regime===level&&r.strategy==='Iteration '+s);
const ev=(name,s)=>E.events.find(r=>r.event===name&&r.strategy==='Iteration '+s);
const rec=s=>E.recost.find(r=>r.strategy==='Iteration '+s);
const src={perf:'outputs/iteration_4_substages_summary/performance_comparison.csv',
 active:'outputs/iteration_4_substages_summary/active_performance.csv',
 events:'outputs/macro_iterations_4_4.2_4.3/event_results.csv',
 regimes:'outputs/macro_iterations_4_4.2_4.3/regime_results.csv',
 vix:'outputs/macro_iterations_4_4.2_4.3/vix_recost_results.csv',
 method:'docs/ITERATION_4_SUBSTAGES.md',
 protocol:'configs/us_high_cap_substages.json',
 macro:'outputs/macro_iterations_4_4.2_4.3/METHODS.md'};

function text(s,content,x,y,w,h,size=24,color=C.ink,bold=false){
 const shape=s.shapes.add({geometry:'textbox',position:{left:x,top:y,width:w,height:h},fill:'none',line:{fill:'none',width:0}});
 shape.text=content;shape.text.style={fontSize:size,typeface:FONT,color,bold,verticalAlignment:'top',insets:0,wrap:'square',autoFit:'none'};return shape;
}
function slide(title,subtitle,source,notes){
 const s=P.slides.add();s.background.fill=C.white;
 text(s,title,58,38,1164,100,42,C.ink,true);
 if(subtitle)text(s,subtitle,60,137,1150,50,22,C.muted);
 text(s,source,60,667,1080,30,13,C.muted);
 text(s,String(P.slides.items.length).padStart(2,'0'),1170,667,50,25,15,C.muted);
 s.speakerNotes.text=notes+'\n\nEvidence / sources (paths relative to Kati_tryout):\n'+source;
 return s;
}
function paragraphs(s,items,x=60,y=205,w=1150,size=26,gap=116){
 items.forEach((v,i)=>text(s,v,x,y+i*gap,w,gap-16,size));
}
function insight(s,heading,body,x=825,y=218,w=385){
 text(s,heading,x,y,w,70,28,C.teal,true);
 text(s,body,x,y+86,w,300,25);
}
function table(s,heads,rows,{x=60,y=205,w=1150,h=350,widths,size=22}={}){
 const values=[heads,...rows];
 const t=s.tables.add({rows:values.length,columns:heads.length,left:x,top:y,width:w,height:h,values,
   ...(widths?{columnWidths:widths}:{})});
 t.borders.assign({fill:'#CEDBE2',style:'solid',width:.7});
 for(let r=0;r<values.length;r++)for(let c=0;c<heads.length;c++){
  const cell=t.getCell(r,c);cell.text.style={fontSize:size,typeface:FONT,color:r===0?C.white:C.ink,bold:r===0,insets:9,verticalAlignment:'middle'};
  cell.fill=r===0?C.ink:(r%2?'#F1F6F8':C.white);
 }
 tableOwners.push(P.slides.items.length);return t;
}
function chart(s,categories,series,{x=60,y=205,w=735,h=395,type='bar',format='0.0',axis='',legend=true,min,max}={}){
 const ch=s.charts.add(type,{position:{left:x,top:y,width:w,height:h},categories,
  series:series.map((r,i)=>({name:r.name,values:r.values.map(v=>Number(v.toPrecision(10))),fill:COLORS[i%COLORS.length],
    line:{fill:COLORS[i%COLORS.length],width:2.8,style:'solid'},valuesFormatCode:format})),
  barOptions:{direction:'column',grouping:'clustered',gapWidth:85},hasLegend:legend,
  legend:{position:'bottom',overlay:false,textStyle:{fontSize:19,fill:C.ink}},
  xAxis:{tickLabelPosition:'low',textStyle:{fontSize:19,fill:C.muted},line:{fill:'#CFDCE2',width:1}},
  yAxis:{title:axis,numberFormatCode:format,textStyle:{fontSize:18,fill:C.muted},
    majorGridlines:{fill:'#E2EAEE',width:.6},...(min!==undefined?{min}:{}),...(max!==undefined?{max}:{})},
  chartFill:C.white,plotAreaFill:C.white,
  dataLabels:{showValue:type==='bar',position:'outEnd',numberFormatCode:format,textStyle:{fontSize:18,fill:C.ink}}});
 applyPresentationChartFont(ch,{fontFamily:FONT});chartOwners.push(P.slides.items.length);return ch;
}

// 1
{
 const s=P.slides.add();s.background.fill=C.ink;
 text(s,'Kati_tryout',70,72,1080,55,30,'#8DD4D0',true);
 text(s,'Economic interpretation\nof iterations 4, 4.2 and 4.3',70,192,1120,200,57,C.white,true);
 text(s,'Performance, macro stress and the assumptions behind the results',73,445,1090,88,30,C.white);
 text(s,'US high-cap portfolios • Saved test returns: January 2020 to December 2025',73,625,1120,32,20,'#B7CDD7');
 s.speakerNotes.text='This deck analyses the current Kati_tryout Base-anchored chain. Iteration 4 is the benchmark-relative market anchor, 4.2 changes historical validation to executed active utility, and 4.3 adds a fixed one-SE simplicity rule. These names refer to experiment folders, not report section numbers. The previously discussed Wee Kiat combination is a separate project and supplies none of these results. Every reported performance number comes from the saved 72-month Kati test portfolios. The discussion separates observations, accounting identities, plausible mechanisms and untested claims. Macro regimes are retrospective diagnostics rather than inputs to a fitted macro timing strategy. The repeated use of the same research sample limits claims about future performance.\nSources: '+src.perf+'; '+src.method;
}
// 2
{
 const s=slide('The clearest changes are lower costs and active risk','Economic reading of the three stages',src.perf+'; '+src.active,
 'Iteration 4 changes the economic mandate from a largely independent absolute-risk portfolio to a market portfolio with learned active tilts. Its large performance improvement against Base therefore mixes market exposure and learning quality. Iteration 4.2 improves the realism of candidate validation but barely changes realised economic outcomes. Iteration 4.3 reduces feature complexity and strengthens regularisation, with lower active risk and turnover. This supplies evidence of a cheaper and more benchmark-like implementation in the inspected sample. It does not demonstrate stable alpha or statistically superior Sharpe. In particular, higher net return and a slightly higher Sharpe coexist with lower absolute utility at gamma 10. The conclusions depend on what the investor wants: active returns, benchmark fidelity, total-risk utility or low implementation cost.');
 paragraphs(s,[
 'Iteration 4 restores market exposure. Its success against Base does not establish incremental net alpha against Market.',
 'Iteration 4.2 changes the validation method, but adds only 0.22 bp of annual net return versus 4.',
 'Iteration 4.3 cuts costs and active risk. Its higher net return does not improve every investor objective.'
 ],60,205,1140,28,135);
}
// 3
{
 const s=slide('Experimental scope and investor objectives','Same saved sample, universe, execution assumptions and reference basket',src.method+'; '+src.protocol,
 'All three stages use the same US high-cap portfolio universe and the frozen 50 characteristics selected with 2005–2014 information. Models update coefficients annually and portfolios trade monthly. The test window has 72 months from January 2020 to December 2025. Iteration 2 is excluded from the current chain. Active risk aversion remains 174.1 after the original pretest calibration and is never recalibrated to make realised test tracking error equal 1%. All methods pay quadratic modelled trading costs including the prescribed exit handling. Market is a value-weighted portfolio of the same basket with its own costs, not a costless broad-market index. Reported net Sharpe uses the standard deviation of gross returns. These details matter because changing any reference, dates, cost convention or risk denominator could reverse a small ranking.');
 table(s,['Item','Specification'],[
 ['Research chain','Base, then 4, 4.2 and 4.3. Iteration 2 excluded'],
 ['Test evidence','72 monthly observations, 2020–2025'],
 ['Active mandate','Market plus learned tilts, frozen gamma_TE = 174.1'],
 ['Nominal TE target','1% in original pretest calibration, not a realised cap'],
 ['Cost and Sharpe','Quadratic impact. Net mean divided by gross-return SD'],
 ['Market reference','Same stock basket, value weighted, own trading costs']
 ],{h:390,widths:[285,865],size:23});
}
// 4
{
 const s=slide('Three scores answer different economic questions','The portfolio criterion must match the conclusion',src.method+'; scripts/jkmp/evaluation/metrics.py',
 'The original learning proxy is a quadratic function of the transformed signal returns and risk/cost sufficient statistics. It is exact for that proxy but need not equal the realised score of the implemented portfolio, because positions and policy transitions matter. Executed active utility uses mean net active return minus gamma_TE/2 times the sample variance of gross active return. Absolute utility instead penalises the variance of total gross returns using gamma 10. Net Sharpe divides the mean net excess return by the gross-return SD. None of these quantities has an identical ranking in general. A strategy can have less active risk and higher active utility while moving closer to Market and thereby increasing total variance. That is precisely why 4.3 need not dominate 4.2 for an absolute-risk investor.');
 paragraphs(s,[
 'Learning proxy: mean(r̃ᵀβ − ½ βᵀΣ̃β). Iteration 4 selects the highest historical proxy score.',
 'Executed active utility: 12 × [mean(net active return) − 174.1/2 × Var(gross active return)].',
 'Absolute utility: 12 × mean(net excess return) − 10/2 × annual gross variance. Net Sharpe uses gross-return SD.'
 ],60,210,1135,27,130);
}
// 5
{
 const s=slide('Headline returns hide different risk and cost choices','Annual arithmetic statistics, 2020–2025',src.perf,
 'Returns are excess returns after modelled trading costs and are annualised arithmetic monthly means, not CAGR. Market earns 15.1539% per year, compared with 15.1354%, 15.1375% and 15.2004% for 4, 4.2 and 4.3. These total portfolio returns are extremely close because each is overwhelmingly a market portfolio. The annual active differences are -1.85, -1.64 and +4.65 basis points. Gross volatilities are 17.39%, 17.39% and 17.46%. Costs are 5.95, 6.12 and 1.89 basis points annually. The slight total Sharpe differences should not be confused with active information ratios. Every row uses identical dates and the paper convention for gross risk. Small differences in precision or labels can otherwise create misleading claims of dominance.');
 table(s,['Metric','4','4.2','4.3','Market'],[
 ['Net return / year',...stages.map(s=>pct(per(s).R_TC,4)),pct(E.performance.find(r=>r.strategy==='Market').R_TC,4)],
 ['Net active return (bp/yr)',...stages.map(s=>bp(act(s).annual_active_net)),'0.00'],
 ['Gross volatility',...stages.map(s=>pct(per(s).Vol,3)),'17.510%'],
 ['Net Sharpe',...stages.map(s=>f(per(s).SR_net,6)),'0.865425'],
 ['Cost (bp/year)',...stages.map(s=>bp(per(s).TC)),'3.20'],
 ['Mean ex-ante TE',...stages.map(s=>pct(per(s).mean_ex_ante_TE,3)),'0.000%']
 ],{h:385,widths:[390,190,190,190,190],size:22});
}
// 6
{
 const s=slide('Iteration 4 changes the mandate more than the forecast','The market anchor restores exposure that Base lacked',src.perf+'; outputs/base/us_large/table2_test.csv',
 'Base Portfolio-ML earns only 0.1171% net annually on this sample. Iteration 4 earns 15.1354%, close to Market at 15.1539%. This large gap should not be interpreted as 15 percentage points of newly discovered alpha. Iteration 4 deliberately carries the value-weighted market and learns active tilts around it. A simple OLS regression of monthly gross portfolio returns on the same basket Market gross returns gives beta 0.9928 and R-squared 99.915%. This regression is descriptive and its intercept is not robustly tested alpha. The mandate change brings equity-market systematic exposure back into the portfolio, so the appropriate incremental test is against Market and a simple risk-matched benchmark. Superiority over an underexposed absolute-risk Base is economically different from incremental predictive value.');
 chart(s,['Base','Iteration 4','Market'],[{name:'Annual net excess return (%)',values:[.1171106465,per('4').R_TC*100,15.1538892912]}],{legend:false,axis:'Percent per year'});
 insight(s,'Beta = 0.9928','Market gross returns explain 99.915% of iteration 4’s monthly gross-return variation. The result is consistent with an enhanced-index mandate.');
}
// 7
{
 const s=slide('Iteration 4’s gross active gain does not cover extra costs','Incremental economics against the same-universe Market',src.active,
 'The annual gross active gain of iteration 4 is 0.8881 basis points. Its costs exceed Market by 2.7407 basis points, leaving net active return of -1.8526 basis points annually. Therefore the result does not demonstrate positive net active value on this sample. Its net Sharpe can still slightly exceed Market because its variance is lower and its market beta is just below one. Such a variance reduction may be useful to a particular investor, but it should be attributed to the appropriate risk-return objective rather than described as proven alpha. The model accounts for quadratic costs and exits but omits explicit financing, short-borrow and management fees. Even small additional operational frictions could matter relative to an active return measured in single basis points. This is a sensitivity concern, not a quantified claim about actual omitted costs.');
 table(s,['Measure','Value'],[
 ['Gross return above Market','+0.888 bp/yr'],['Extra trading costs versus Market','−2.741 bp/yr'],
 ['Net return above Market','−1.853 bp/yr'],['Realised annual gross tracking error','0.5231%'],['Net information ratio','−0.0354']
 ],{x:60,y:215,w:720,h:325,widths:[515,205],size:23});
 insight(s,'A lower-risk market portfolio','A small Sharpe improvement can arise from lower total risk even when the active book earns a negative net return.');
}
// 8
{
 const s=slide('Iteration 4 retains substantial market crash exposure','Relative protection is small compared with the absolute loss',src.events+'; '+src.perf,
 'The market anchor makes sense for an investor whose benchmark is a long equity allocation. It does not remove the drawdown of that allocation. During the configured February–April 2020 window, iteration 4 loses 4.6929%, versus Market losing 4.9976%, a relative advantage of 30.47 basis points. During all of 2022 it loses 23.3575%, versus Market losing 23.8124%, a relative advantage of 45.49 basis points. Both are additive window excess-return totals and the COVID window includes the April rebound. This supports the narrow statement that the active overlay modestly helped in those chosen windows. It does not establish crash insurance, positive absolute returns in stress, or tail-risk hedging. Monthly observations cannot identify intramonth peak-to-trough losses or execution failures.');
 chart(s,['COVID (3 months)','2022 (12 months)'],[
 {name:'Iteration 4 net return (%)',values:[100*ev('COVID crash','4').net_total,100*ev('2022 hikes / bear market','4').net_total]},
 {name:'Market net return (%)',values:E.events.filter(r=>r.strategy==='Market'&&['COVID crash','2022 hikes / bear market'].includes(r.event)).map(r=>100*r.net_total)}
 ],{axis:'Window total (%)'});
 insight(s,'Relative ≠ absolute protection','The active overlay softened the chosen losses by 30 and 45 bp. It still carried the market’s large downside exposure.');
}
// 9
{
 const s=slide('Iteration 4.2 evaluates each candidate’s executed book','Validation changes while coefficients and execution stay fixed',src.method+'; scripts/active_validation.py',
 'Iteration 4.2 retains the original signal construction, coefficient fits, covariance estimates, execution recursion and fixed gamma_TE of 174.1. Each of 1,414 fixed hyperparameter candidates starts from value weights in December 2014, earns validation returns from 2015, carries its own inherited positions and pays the cost of annual coefficient changes and exits. The annual score uses only realised returns through December of the prior year. Candidates rank by executed active utility. This addresses a genuine modelling distinction: a signal-level objective may rank implementations differently after the complete inherited-state recursion. However, the historical candidate book and the actual selected policy do not have the same inherited holdings. The selected policy changes hyperparameters, whereas the shadow candidate keeps its own fixed hyperparameters. Actual switch costs are charged after selection, but validation does not exactly anticipate every future policy transition.');
 paragraphs(s,[
 '1,414 shadow books carry their own inherited weights, annual refits, exits and trading costs.',
 'Each December, select the highest executed historical active utility using only returns already observed.',
 'Remaining approximation: the selected policy’s holdings differ from each fixed-candidate book. Future switching costs are charged, but not perfectly anticipated.'
 ],60,205,1145,27,133);
}
// 10
{
 const s=slide('The pretest evidence shows strong proxy agreement','More realistic validation did not reveal a broken original score',src.method+'; outputs/iteration_4.2/us_large/rationale/statistics.json',
 'The pretest diagnosis uses 60 validation months ending December 2019 and compares five December rankings. Mean rank correlation between the learning proxy and executed active utility is 0.97335. The chosen winner differs in two of five Decembers, but the final December 2019 winner is identical and the reported final executed utility gap is zero. This gives a reasonable motivation for testing an alternative validation implementation, but it supplies limited evidence that the original proxy was materially misranking the candidate that starts the test sample. The code explicitly makes no claim of a numerical computation error in the original proxy. Higher implementation fidelity and superior future performance are separate propositions. The same-candidate starting choice also helps explain why 2020 outcomes for stages 4 and 4.2 are identical.');
 table(s,['Pretest diagnostic','Result'],[
 ['Validation window','2015–2019, 60 months'],['Candidates','1,414'],
 ['Mean December rank correlation','0.973'],['Same winner','3 of 5 Decembers'],
 ['Final 2019 winner','Same under both selectors'],['Final executed-score gap','Zero']
 ],{x:60,y:210,w:720,h:355,widths:[480,240],size:23});
 insight(s,'Implementation fidelity is a method benefit','The saved pretest evidence does not establish a coding error, nor a guaranteed performance gain from replacing the proxy.');
}
// 11
{
 const d=E.decompositions[0];
 const s=slide('Iteration 4.2 produces a very small economic change','Annual differences versus iteration 4',src.perf+'; economic_analysis_slides/evidence.json',
 'The annual gross return increases by 0.3956 basis points, but costs also increase by 0.1785 basis points. The resulting net gain is only 0.2171 basis points annually. Absolute utility rises by 0.7564 basis points per year because gross risk falls slightly. Mean ex-ante tracking error rises from 0.5579% to 0.5697%, so this particular implementation is not simply lower-risk overall: active risk and total risk move in different ways. Bootstrap support for a higher net Sharpe is 66.88%, below the historical 80% gate. Both bounds of the Sharpe-difference interval are very close to zero. The defensible outcome is that the executed selector behaves similarly on this sample and gives a more explicit validation/accounting interpretation. There is weak economic incentive to claim improvement from such a small net return difference.');
 chart(s,['Gross gain','Extra cost','Net gain'],[{name:'Annual difference (bp)',values:[d.gross_change_bp,-d.cost_saving_bp,d.net_change_bp]}],{legend:false,axis:'Basis points per year',format:'0.000'});
 insight(s,'Net gain: 0.217 bp/year','The difference is economically small and bootstrap support is 66.88%. More realistic validation did not deliver a large observed performance gain.');
}
// 12
{
 const s=slide('Annual feature counts identify the actual model changes','Return year uses the preceding December’s choice',
 'outputs/iteration_{4,4.2,4.3}/us_large/chosen.csv',
 'The exact saved feature counts differ from earlier informal descriptions. Iteration 4 uses p=512 in every test year from 2020 to 2025. Iteration 4.2 also uses p=512 throughout that same test period. It changes ridge and, outside the test start, candidate choices rather than systematically reducing the number of features. Iteration 4.3 selects p=64,128,128,64,8,8 across 2020–2025, and in 2024–2025 chooses the maximum ridge penalty of approximately 22026.47. Its regularisation and smaller feature count are consistent with smaller active bets and reduced turnover. The data do not isolate the contribution of fewer features from the contribution of stronger ridge or different RFF variance. The boundary selection may reflect scarce reliable evidence, but it is not proof that the smallest possible model is universally optimal.');
 table(s,['Return year','4: p','4.2: p','4.3: p'],[2020,2021,2022,2023,2024,2025].map(y=>[String(y),...stages.map(s=>String(E.choices[s].find(r=>r.year===y).p))]),
 {x:60,y:205,w:740,h:370,widths:[230,170,170,170],size:25});
 insight(s,'The simplicity change is in 4.3','For 2024–2025, 4.3 chooses p=8 and the maximum ridge penalty. This is consistent with stronger shrinkage toward the benchmark.');
}
// 13
{
 const s=slide('Iteration 4.3 accepts a score loss to reduce complexity','The one-SE rule deliberately prefers a simpler eligible candidate',src.method+'; outputs/iteration_4.3/us_large/rationale/statistics.json',
 'For each December, iteration 4.3 bootstraps the best candidate’s executed utility with 2,000 paired circular six-month-block draws, recomputing mean and sample variance in each draw. All candidates with scores at least best score minus one standard error are eligible. The deterministic tie-break selects fewer features, then stronger ridge, smaller RFF variance and finally candidate id. At December 2019, the best validation utility is 0.0038528 annually, its bootstrap standard error is 0.0029631, and the threshold is 0.0008897. There are 182 eligible candidates, and the rule chooses p=64 rather than the best-scoring p=512 candidate. The best remains in the bootstrap top set only 3.6% of draws. This instability motivates caution, but using the winner’s one SE does not create a confidence set for pairwise performance differences or correct the search over 1,414 candidates.');
 paragraphs(s,[
 'Eligible set: executed score ≥ best score − one bootstrap standard error.',
 'December 2019: 182 of 1,414 candidates qualify. The rule chooses p=64 instead of the highest-score p=512.',
 'The winner’s bootstrap top-set frequency is only 3.6%. This motivates a robustness experiment, not a formal equivalence claim.'
 ],60,205,1140,27,133);
}
// 14
{
 const d=E.decompositions[1];
 const s=slide('Cost reduction explains two-thirds of 4.3’s net gain','Arithmetic decomposition versus iteration 4.2',src.perf+'; economic_analysis_slides/evidence.json',
 'Iteration 4.3 gains 6.28696 basis points of annual net return relative to 4.2. The gross-return contribution is 2.05743 basis points, while the saving in modelled trading costs is 4.22952 basis points. Therefore about 67.3% of the net difference is accounted for by lower costs. Monthly turnover drops from 4.1216% to 1.6448%, a reduction of about 60.1%. Mean ex-ante tracking error also drops by about 64.7%. This pattern is economically consistent with a less active implementation. The decomposition is an accounting identity, not a causal experiment isolating regularisation, feature count, candidate transitions or stock selection. In particular, the slightly higher gross return could reflect beta, stock composition, market timing, realised luck or a combination. No factor attribution identifies it as persistent skill.');
 chart(s,['Gross return gain','Cost saving','Net gain'],[{name:'Annual contribution (bp)',values:[d.gross_change_bp,d.cost_saving_bp,d.net_change_bp]}],{legend:false,axis:'Basis points per year',format:'0.00'});
 insight(s,'67.3% from lower costs','The clearest mechanism in the saved accounting is reduced implementation expense. Gross-return improvement is smaller and remains unattributed.');
}
// 15
{
 const d=E.decompositions[1];
 const s=slide('Higher Sharpe coexists with lower absolute utility','Iteration 4.3 does not dominate 4.2 for every investor',src.perf+'; economic_analysis_slides/evidence.json',
 'Annual utility at gamma 10 equals annual net excess return minus gamma/2 times annual gross variance. Between 4.2 and 4.3, net return increases by 6.28696 basis points but the additional variance penalty rises by 12.01328 basis points, so absolute utility falls by 5.72633 basis points annually. Sharpe still rises slightly because it has a different trade-off between mean and risk. Keeping the saved returns fixed, the gamma value that makes the two absolute utilities equal is 2 times the net-return difference divided by the annual gross-variance difference, approximately 5.2333. An investor with gamma above that threshold prefers 4.2 under this sample mean-variance criterion, while one below prefers 4.3. This is a descriptive preference comparison on fixed returns, not a refit at a new gamma and not an optimal investor recommendation.');
 table(s,['4.3 minus 4.2','Value'],[
 ['Net-return gain','+6.287 bp/yr'],['Additional variance penalty at gamma 10','−12.013 bp/yr'],
 ['Absolute utility change','−5.726 bp/yr'],['Net Sharpe change','+0.000163']
 ],{x:60,y:210,w:745,h:300,widths:[535,210],size:24});
 insight(s,'Preference crossover: gamma ≈ 5.23','At the configured absolute gamma of 10, 4.2 has higher utility. The lower-cost stage 4.3 is not an unqualified economic improvement.');
}
// 16
{
 const s=slide('The nominal 1% risk budget is increasingly unused','Frozen risk aversion allows the selected policy’s active risk to change',src.perf+'; '+src.active+'; '+src.method,
 'The original 1% tracking-error value is a pretest calibration target for stage 4. It is not a contractual realised cap or an allocation enforced in every test month. The frozen gamma_TE=174.1 produces test-period mean ex-ante tracking errors of 0.5579%, 0.5697% and 0.2011%. Realised gross tracking errors are 0.5231%, 0.5375% and 0.2321%. Stage 4.3 uses about one-fifth of the original nominal annual risk target. Lower active risk is consistent with caution, but it also changes the aggressiveness of the implementation. A comparison of net returns alone is therefore not risk matched. It does not violate a hard constraint, because no such constraint was implemented. It does weaken language asserting that all stages pursue the same effective 1% risk allocation. Recalibrating after observing test results would create an additional research choice.');
 chart(s,['4','4.2','4.3'],[
 {name:'Mean ex-ante TE (%)',values:stages.map(s=>per(s).mean_ex_ante_TE*100)},
 {name:'Realised gross TE (%)',values:stages.map(s=>act(s).realized_gross_TE*100)},
 {name:'Original nominal target (%)',values:[1,1,1]}],{axis:'Annual tracking error (%)',max:1.2,format:'0.000'});
 insight(s,'Lower risk is part of the result','Stage 4.3 uses much less active risk. A matched-risk, predeclared comparison is needed before attributing its outcome solely to model quality.');
}
// 17
{
 const s=slide('The bootstrap does not establish superior Sharpe for 4.3','Conditional support compares different references on the same 72 months',
 'outputs/iteration_{4,4.2,4.3}/us_large/decision.json',
 'The P(test) statistic is the fraction of 10,000 paired circular six-month-block resamples in which the candidate has a higher net Sharpe than its specified reference. It conditions on saved portfolios and does not repeat the entire nested model-selection and research process. Stage 4 has 99.63% support against Base, but this comparison combines a mandate change with the portfolio method. Stage 4.2 has 66.88% support against 4 and stage 4.3 has 53.17% against 4.2. The approximate 95% bootstrap intervals for Sharpe differences include zero for both refinements: [-0.000739,0.001467] and [-0.020706,0.018839]. Their retention is a research instruction, not satisfaction of the original 80% gate. These frequencies are not conventional p-values or probabilities of future superiority. The repeated inspected test sample is not an independent confirmation.');
 table(s,['Candidate','Reference','P(better Sharpe)','Retention meaning'],[
 ['4','Base','99.63%','Passes original 80% rule'],
 ['4.2','4','66.88%','Research retention, no gate'],
 ['4.3','4.2','53.17%','Research retention, no gate']
 ],{x:60,y:225,w:1150,h:240,widths:[180,200,300,470],size:25});
 text(s,'The 95% Sharpe-difference intervals for 4.2 and 4.3 both include zero.',65,520,1120,80,28,C.red,true);
}
// 18
{
 const s=slide('COVID and 2022 favour the more active overlays','Window totals reveal modest protection relative to Market',src.events,
 'All stages underperform cash on a net excess-return basis in the two specified stress windows. In February–April 2020, relative returns against Market are +30.47 basis points for 4 and 4.2 and +21.37 for 4.3. During 2022 the figures are +45.49, +43.32 and +24.36 basis points. The more benchmark-like 4.3 gives up some protection supplied by the larger active tilts in the earlier implementations. Its lower turnover and lower active variance do not automatically make it the best crisis performer. This is a key economic trade-off between implementation conservatism and the potential benefit of differentiated positions. The event windows were configured in advance of this macro report, but they are still observations in the previously inspected research sample. They are not evidence that the model predicts the macro event.');
 chart(s,['COVID: N=3','2022: N=12'],stages.map(s=>({name:'Iteration '+s,values:[10000*ev('COVID crash',s).active_net_total,10000*ev('2022 hikes / bear market',s).active_net_total]})),{axis:'Window net return minus Market (bp)'});
 insight(s,'A trade-off, not universal safety','Stage 4.3’s smaller active book gives up some of the relative cushion that 4 and 4.2 delivered in these two windows.');
}
// 19
{
 const s=slide('SVB and April 2025 favour benchmark fidelity','One-month results cannot establish crisis forecasting skill',src.events+'; '+src.macro,
 'In March 2023 the total equity basket has a positive net excess return of about 5.33% despite the SVB banking crisis. Stages 4 and 4.2 gain about 5.16%, and 4.3 gains 5.30%. Their relative losses are 16.58,16.52 and 2.95 basis points. In April 2025 Market loses 0.3878%, versus losses of 0.5400%,0.5433% and 0.3936%. The corresponding relative losses are 15.22,15.55 and 0.57 basis points. These observations are consistent with 4.3 avoiding some unsuccessful active deviations from Market. They do not show a direct hedge of bank failures or tariff news. Sector and stock attribution would be required to explain channels. A crisis label does not imply the broad basket must lose over the whole calendar month. Monthly aggregation mixes the event, policy response, rebound and other news.');
 chart(s,['SVB: N=1','April 2025: N=1'],stages.map(s=>({name:'Iteration '+s,values:[10000*ev('SVB / regional banks',s).active_net_total,10000*ev('Tariff shock',s).active_net_total]})),{axis:'Window net return minus Market (bp)'});
 insight(s,'Less deviation limits active mistakes','The observed benefit is consistent with a smaller active book. One month cannot distinguish skill, sector exposure and luck.');
}
// 20
{
 const s=slide('VIX re-costing changes annual performance only slightly','Unchanged orders and gross returns under a common impact multiplier',src.vix+'; '+src.macro,
 'The monthly cost scale is formation-month mean VIX divided by mean VIX across the 72 formation months from December 2019 through November 2025. Because impact costs are linear in the impact coefficient for fixed trades, stressed cost equals original cost times the scale. Stage 4 costs rise from 5.9453 to 6.0015 basis points annually, 4.2 from 6.1237 to 6.1994, and 4.3 from 1.8942 to 1.8968. The utility and net-return reductions exactly equal the cost increases because gross returns and risk do not change. This small response reflects small baseline trading expenses and the distribution of trading across high and low VIX months. The normalised scenario can also reduce costs in calm months. It is not an always-higher-cost crisis multiplier. Market costs actually decrease in the same full-window scenario.');
 chart(s,['4','4.2','4.3'],[
 {name:'Original cost (bp/year)',values:stages.map(s=>10000*rec(s).cost_annual)},
 {name:'VIX re-costed (bp/year)',values:stages.map(s=>10000*rec(s).vix_cost_annual)}],{axis:'Basis points per year',format:'0.000'});
 insight(s,'Small cost sensitivity in this scenario','Annual cost increases are 0.056, 0.076 and 0.003 bp. No portfolio is re-optimised or forced to unwind.');
}
// Additional economic interpretation: combined orders and scenario normalisation.
{
 const s=slide('An active overlay can cost less than the Market book','Quadratic costs depend on the combined orders',src.perf+'; scripts/jkmp/portfolio/accounting.py',
 'Market has annual modelled trading costs of3.2046 basis points, compared with1.8942 for4.3. It would be incorrect to assume that adding active positions must add nonnegative costs on top of the benchmark cost as separately calculated. If the actual total trade is decomposed into a benchmark trade plus an active trade, the quadratic cost contains a cross term. That term can be negative when the active trade offsets some of the benchmark trade. The active policy can also smooth or defer benchmark rebalancing. The algebra establishes that the saved cost ordering is possible and does not itself imply an accounting error. It does not identify the exact size of trade netting in this particular run, which would require a stock-order cross-term attribution. The proxy active learning objective also approximates benchmark rebalancing, so executed validation must still be interpreted with its stated inherited-state limitations.');
 text(s,'TC(Δb + Δa) = TC(Δb) + TC(Δa) + W × ΔbᵀΛΔa',64,215,1130,95,32,C.teal,true);
 paragraphs(s,[
 'Annual costs: Market 3.20 bp, iteration 4.3 1.89 bp. An active policy need not trade the benchmark’s orders plus an independent extra order book.',
 'When active and benchmark orders offset, the cross term can be negative. This makes the ordering possible, but exact attribution requires stock-order analysis.'
 ],64,350,1135,27,132);
}
{
 const s=slide('The VIX multiplier is not uniformly adverse','Full-window normalisation makes the average cost effect depend on trade timing',src.vix+'; '+src.macro,
 'The multiplier s is VIX divided by its mean across all72 formation months, so the average multiplier equals1. Under unchanged trades the difference between annual stressed and original costs is12 times mean[TC(s−1)], which equals12 times the population covariance between monthly cost and the multiplier. A small aggregate cost change can therefore coexist with large high-VIX multipliers if low-cost and low-VIX months offset other months. The saved Market annual cost falls by0.1044 basis points, demonstrating that the defined scenario is not always adverse for every portfolio. This result does not refute a relationship between volatility and transaction costs. It follows from normalisation and the particular joint distribution of trades and VIX. An additional scenario using only multipliers at least1 or fixed2x/3x impact would answer a different and more uniformly adverse question. Such a scenario is a proposed extension, not a result reported here.');
 text(s,'Mean(s) = 1     and     Δ annual TC = 12 × Mean[TC × (s − 1)]',64,215,1145,95,31,C.teal,true);
 paragraphs(s,[
 'The scenario raises costs in high-VIX months and lowers them in low-VIX months. The timing of actual trading determines the full-sample effect.',
 'Market’s annual cost falls by 0.104 bp. A fixed 2× or 3× multiplier would test a different, uniformly higher-cost assumption.'
 ],64,350,1135,27,132);
}
// 21
{
 const s=slide('The VIX scenario leaves major liquidity risks untested','A narrow price-impact sensitivity does not identify full crisis resilience',src.macro+'; scripts/jkmp/portfolio/accounting.py',
 'The scenario applies the same volatility-linked scale to all stocks, while actual liquidity may vary by security, trading venue, dealer balance sheet and order size. VIX measures expected equity volatility and is not itself a direct measure of bid-ask spreads, execution capacity or funding availability. The re-costing keeps the historical holdings, return path, turnover, wealth accounting and trading schedule fixed. It therefore does not model cash redemptions, forced liquidation, widening covariance estimates, intramonth order execution, price feedback, financing constraints or a model that responds to higher costs. These are omissions of this diagnostic rather than observed violations of a particular market law. Using the full-window average VIX and realised monthly means would be look-ahead if used for a live trading rule, but here they are explicitly used after the fact as stress labels. A real-time signal requires lagged or predeclared information.');
 table(s,['Assumption in this test','Economic limit'],[
 ['One VIX multiplier across stocks','No security-specific liquidity shock'],
 ['Historical orders and holdings fixed','No adaptive execution or forced liquidation'],
 ['Gross returns and covariance fixed','No price feedback or stress correlation change'],
 ['Full-window normalisation','Retrospective diagnostic, unavailable ex ante']
 ],{x:60,y:210,w:1150,h:345,widths:[500,650],size:24});
}
// 22
{
 const s=slide('VIX regimes expose a smaller active footprint in 4.3','Conditional annualised net return above Market',src.regimes,
 'Each VIX tercile contains 24 monthly observations and is defined using the complete 2020–2025 monthly VIX distribution. In the high-VIX group the annualised net active returns are +28.47,+27.87 and +11.55 basis points. The mid-VIX group is -40.47,-40.62 and -1.23 basis points, and the low group is +6.44,+7.84 and +3.63. Thus 4.3 sacrifices some favourable active performance in high-VIX months but avoids much of the unfavourable active outcome in medium-VIX months. This is consistent with less active exposure. It does not identify VIX timing skill, because the portfolio did not select a regime-specific policy. The regime groups contain nonconsecutive observations from different calendar years and partly confound volatility with other market conditions. Same-sample annualisation does not make 24 months independent years.');
 chart(s,['Low: N=24','Mid: N=24','High: N=24'],stages.map(s=>({name:'Iteration '+s,values:['low VIX','mid VIX','high VIX'].map(v=>10000*reg('vix_regime',v,s).active_net_annual)})),{axis:'Annualised net active return (bp)'});
 insight(s,'Conservatism helps unevenly','Stage 4.3 avoids the largest mid-VIX shortfall, but delivers less high-VIX outperformance. There is no uniform regime dominance.');
}
// 23
{
 const s=slide('Rate-regime results do not prove a duration hedge','Labels reflect effective-rate changes over three months',src.regimes+'; '+src.macro,
 'The rate labels use the change in FEDFUNDS over three months. A rise greater than 0.10 percentage point is hiking, a fall below -0.10 is cutting, and the middle band is on hold. There are 20,16 and36 months respectively. During hiking-labelled months, stages 4 and4.2 underperform Market by14.40 and16.09 basis points annualised, while4.3 is ahead by1.34. During cutting-labelled months the active returns are7.64,8.13 and20.60 basis points. During on-hold months they are0.90,2.05 and-0.60. These conditional associations are economically useful descriptions, but they do not estimate an exposure to interest-rate surprises or duration. Equity composition, valuations, earnings, financial-sector conditions and time-period effects may coexist. The labels are not contemporaneous FOMC decisions, and overlapping three-month changes create persistence.');
 chart(s,['Hiking: N=20','Cutting: N=16','Hold: N=36'],stages.map(s=>({name:'Iteration '+s,values:['hiking','cutting','on hold'].map(v=>10000*reg('fed_regime',v,s).active_net_annual)})),{axis:'Annualised net active return (bp)'});
 insight(s,'A useful association to investigate','Stage 4.3 fares better in hiking and cutting groups here. Causal interest-rate protection needs factor attribution or rate-shock analysis.');
}
// 24
{
 const s=slide('The recession statistic is especially fragile','Only March and April 2020 enter the recession group',src.regimes+'; https://www.nber.org/news/business-cycle-dating-committee-announcement-july-19-2021',
 'USREC identifies the period following the February2020 peak through the April2020 trough, so this sample contains only two recession months, March and April2020. March is a severe decline and April a rebound. Their average produces a positive annualised mean while their dispersion produces roughly55% annualised volatility and extremely negative mean-variance utility. Annualised active returns are +192.09,+192.09 and+133.34 basis points. These numbers should never be read as expected annual recession alpha or as dozens of independent recession episodes. The high annualised utility penalty is arithmetically consistent with sample variance from two observations, but is economically unstable. The three-month COVID event window includes February and therefore asks a different calendar question. NBER announced the April2020 trough in July2021, so final recession labels were not real-time trading inputs.');
 paragraphs(s,[
 'USREC supplies 2 recession months and 70 expansion months. The recession group contains one crash month and one rebound month.',
 'Annualisation magnifies a tiny sample. Positive average returns can coexist with extreme volatility and negative utility.',
 'Recession resilience remains unestablished. The labels also arrive with a publication delay and differ from the three-month COVID event window.'
 ],60,205,1145,27,133);
}
// 25
{
 const s=slide('Less active risk can still mean more total risk','The covariance with Market determines the distinction',src.active+'; '+src.perf,
 'Write total return as benchmark return plus active return. Then total variance equals benchmark variance plus active variance plus twice their covariance. A larger active book can reduce total variance if its covariance with the benchmark is sufficiently negative. Shrinking that book reduces tracking error while removing part of the market-risk offset. This provides a mathematically valid explanation for the coexistence of smaller active risk and higher total gross variance in4.3. The observed beta rises from0.9926 in4.2 to0.9969 in4.3 and total volatility rises from17.3886% to17.4575%. The mechanism is consistent with benchmark convergence, though a complete stock or factor attribution would be needed to identify its components causally. The relevant result is not a violated variance identity. It is the failure of an informal assumption that lower active risk implies lower total risk.');
 text(s,'Var(r_portfolio) = Var(r_Market) + Var(r_active) + 2 Cov(r_Market, r_active)',64,220,1140,95,30,C.teal,true);
 paragraphs(s,[
 'Tracking error measures the dispersion of the difference from Market. Total volatility measures the risk of the whole equity portfolio.',
 'When active tilts offset some market risk, shrinking them can lower TE while raising total volatility. This helps explain 4.3’s lower absolute utility at gamma 10.'
 ],64,350,1140,27,133);
}
// 26
{
 const s=slide('Calendar years reveal instability hidden by the average','Net active performance changes sign across the test sample',
 'economic_analysis_slides/evidence.json, calculated from saved monthly portfolios',
 'The annual net active totals for stage4 are approximately+28.02,+28.50,+45.49,-44.94,-9.13 and-59.06 basis points across2020–2025. Stage4.2 follows the same broad pattern. Stage4.3 has approximately+19.88,+17.73,+24.36,-41.49,+6.17 and+1.27. Its average advantage partly reflects avoiding active losses in2024–2025, precisely when it chooses p=8 and the strongest ridge penalty. These observations are consistent with restraint during a period when the larger active books struggle. They do not show that this restraint will earn the same benefit in a future period where the active signal is productive. The six annual observations are not an independent stability test and cannot separate structural decay from ordinary noise, changing market opportunities or selection effects.');
 chart(s,['2020','2021','2022','2023','2024','2025'],stages.map(s=>({name:'Iteration '+s,values:Object.values(E.regression.find(r=>r.stage===s).annual_net_active_by_year).map(v=>v*10000)})),{x:60,y:205,w:1140,h:405,axis:'Calendar-year net active return (bp)'});
}
// 27
{
 const s=slide('Which assumptions are challenged by the evidence?','Observed limitations should be distinguished from untested mechanisms',src.method+'; '+src.macro+'; '+src.perf,
 'Several implicit interpretations fail under these results even though the implementation may be internally correct. Higher total Sharpe does not imply more incremental active value, because beta and variance differ. Lower tracking error does not imply lower absolute variance, because benchmark covariance matters. A1% nominal pretest target is not a hard out-of-sample risk constraint. Higher training or executed-validation scores do not guarantee higher future utility. The one-SE eligibility band does not establish statistical equivalence or correct multiple comparisons. Small VIX re-costing losses do not establish a robust liquidity model. Positive performance in a crisis-labelled calendar month does not identify a direct hedge of the crisis. None of the data prove that the quadratic cost function, estimated covariances or monthly trading model failed in real markets. Those remain untested modelling risks until broader evidence or specific diagnostics are available.');
 table(s,['Underlying claim','Assessment from these results'],[
 ['Higher Sharpe means better absolute utility','Contradicted by 4.3 versus 4.2 at gamma 10'],
 ['Lower TE means lower total portfolio risk','Contradicted by the saved risk measures'],
 ['Every stage has the same 1% active allocation','Not implemented. Gamma stays fixed'],
 ['One-SE candidates are statistically equivalent','Not established by this heuristic'],
 ['Small VIX cost effect means liquidity resilience','Not established by fixed-order re-costing']
 ],{x:60,y:205,w:1150,h:380,widths:[540,610],size:23});
}
// 28
{
 const s=slide('Conclusions supported for each iteration','The evidence supports different claims at each stage',src.perf+'; '+src.active+'; '+src.method,
 'Stage4 is a large and economically meaningful mandate change relative to the underexposed Base. The overlay stays close to Market, improves selected relative stress outcomes and has negative net active return overall. Stage4.2 makes execution history explicit in validation, with no material realised economic improvement and no strong Sharpe evidence. Stage4.3 demonstrates a lower-cost, lower-active-risk implementation in this sample, with better average net active return and more benchmark-like behaviour. Its active utility improves substantially relative to the earlier overlays and is roughly zero relative to Market at gamma_TE174.1. However, absolute utility falls versus4.2, selected stress protection declines, and its higher Sharpe is statistically weak. Therefore none of the stages warrants a blanket declaration of economic superiority. The conclusions depend on the mandate and objective and require future verification outside the inspected sample.');
 table(s,['Stage','Supported conclusion','Claim requiring more evidence'],[
 ['4','Effective market-anchored mandate','Positive persistent net active alpha'],
 ['4.2','More explicit executed validation','Material future performance improvement'],
 ['4.3','Lower costs and smaller active bets','Uniform risk or utility dominance']
 ],{x:60,y:220,w:1150,h:285,widths:[120,500,530],size:25});
 text(s,'The most defensible improvement is implementation discipline under model uncertainty.',65,552,1130,78,28,C.teal,true);
}
// 29
{
 const s=slide('Further tests that would change the economic conclusion','Predeclared comparisons can separate conservatism from predictive skill',src.method+'; '+src.macro,
 'The next experiments should be specified before inspecting new outcomes. First, compare4.3 with a simple shrunk or lower-risk version of4.2 using validation-only calibration, then evaluate both at comparable ex-ante active risk. This isolates whether simplicity adds value beyond reducing the active allocation. Second, compare the incumbent selected policy with candidate transitions simulated from its actual inherited state, acknowledging the additional path-dependent search problem. Third, examine liquidity shocks that jointly change impact, spreads, covariance and forced-order size, using execution data if available. Fourth, test stock/sector/factor attribution to distinguish beta and composition from forecasting. Finally, use an untouched later period or a prospectively frozen paper-trading evaluation. These recommendations have not been run and must not be represented as existing robustness results.');
 paragraphs(s,[
 'Matched-risk control: compare 4.3 with a validation-calibrated shrunk 4.2 overlay, alongside Market.',
 'Execution and attribution: evaluate actual policy transitions and separate beta, stock composition and cost contributions.',
 'New evidence: freeze choices before an untouched period and broaden liquidity scenarios beyond a common VIX multiplier.'
 ],60,205,1145,27,133);
}
// 30
{
 const s=slide('Evidence, definitions and interpretation boundaries','All portfolio conclusions refer to the saved 2020–2025 Kati sample',
 'Local CSVs, saved portfolios, decision records and official macro chronology',
 'Primary local evidence is performance_comparison.csv and active_performance.csv under iteration_4_substages_summary. Annual choices, one-SE audits and decision records reside in each experiment folder. Macro event, regime, cost and monthly diagnostics reside in macro_iterations_4_4.2_4.3, with SHA256 provenance and independent stock-cost reconstruction. Newly calculated evidence in this deck consists of arithmetic return/cost/risk decompositions, fixed-sample utility crossover, descriptive single-market OLS beta and R-squared, and calendar-year sums of net active returns. No forecast, portfolio refit, causal macro attribution or independent future confirmation was performed. Official chronology: NBER July19,2021 confirms March–April2020 recession months; Federal Reserve March16,2022 marks the start of the2022 tightening; FDIC March10,2023 confirms SVB closure; the White House April2025 order documents reciprocal tariffs. FRED VIXCLS,USREC andFEDFUNDS caches provide the actual macro labels. Research cautions about backtest search follow Bailey et al., The Probability of Backtest Overfitting, https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf. These support methodological caution and do not supply an estimated correction for this project.');
 paragraphs(s,[
 'Local evidence: saved portfolios, performance and active-return tables, annual choices, selection audits and decision.json files.',
 'Macro inputs: cached FRED VIXCLS, USREC and FEDFUNDS. Official event chronology: NBER, Federal Reserve, FDIC and the April 2025 tariff order.',
 'Interpretation: observed sample results and accounting identities. No causal macro claim, portfolio refit or new unseen performance confirmation.'
 ],60,205,1145,27,133);
}

// Content and preview artifacts stay private. Final delivery is the validated PPTX.
await fs.writeFile(path.join(BUILD,'slide_notes.json'),JSON.stringify(P.slides.items.map((s,i)=>({slide:i+1,notes:s.speakerNotes.text})),null,2));
const candidate=path.join(BUILD,'candidate.pptx');
await(await PresentationFile.exportPptx(P)).save(candidate);
console.log('Draft exported: '+P.slides.items.length+' slides');
for(const [i,s] of P.slides.items.entries()){
 const blob=await P.export({slide:s,format:'png',scale:1});
 await fs.writeFile(path.join(BUILD,'previews',`slide-${String(i+1).padStart(2,'0')}.png`),new Uint8Array(await blob.arrayBuffer()));
 console.log(`Rendered ${i+1}/${P.slides.items.length}`);
}
const FINAL=path.join(WORK,'deliverables/Kati_Iterations_4_4.2_4.3_Economic_Analysis_v2.pptx');
const options={workspaceDir:WORK,candidatePath:candidate,finalPath:FINAL,
 pythonExecutable:process.env.RUNTIME_PYTHON,
 integrityValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_package_integrity.py'),
 layoutValidatorPath:path.join(SKILL,'container_tools/inspect_presentation_layout_geometry.py'),
 layoutArgs:['--expected-slide-size-emu','12192000,6858000','--validate-bullet-geometry','--validate-heading-fit',
  ...tableOwners.flatMap(n=>['--require-native-table-slide',String(n)])],
 requiredNativeTableOwnerSlides:tableOwners,requiredNativeChartOwnerSlides:chartOwners,
 materializeLiteralChartWorkbooks:true,fontPolicy:{basis:'design',families:[FONT]},verifyArtifactToolImport:true,
 receiptPath:path.join(BUILD,'validation.json')};
await fs.writeFile(path.join(BUILD,'finalizer_options.json'),JSON.stringify(options,null,2));
if(process.env.DEFER_FINALIZE!=='1'){
 const result=await finalizePresentation(options);
 console.log(JSON.stringify({final:FINAL,slides:P.slides.items.length,result}));
}
