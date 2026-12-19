import React from 'react';

export default function StartupIntro() {
  return (
    <div className="startup-intro" aria-label="SynaptiX Harness startup">
      <div className="startup-core">
        <div className="startup-mark"><span>S</span><span>H</span></div>
        <div className="startup-name"><span>SynaptiX</span><span className="startup-name-light"> Harness</span></div>
        <div className="startup-caption">INTELLIGENT EXECUTION SYSTEM</div>
      </div>
      <div className="startup-sweep" />
    </div>
  );
}
