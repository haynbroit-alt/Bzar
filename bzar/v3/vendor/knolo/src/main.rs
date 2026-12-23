// Pont BZAR v3 : vérifie une image de connaissance Knolo V5 avec le vérificateur
// Rust d'origine (knolo-core-rust, Apache-2.0). Si l'entrée est un pack v4 (.knolo),
// il est d'abord migré en V5 par migrate_v4_to_v5, puis vérifié.
// Sortie : une ligne JSON. Code 0 = valide, 1 = invalide, 2 = usage.
use std::{env, fs, process};

fn esc(s: &str) -> String {
    let mut o = String::new();
    for c in s.chars() {
        match c {
            '"' => o.push_str("\\\""),
            '\\' => o.push_str("\\\\"),
            c if (c as u32) < 0x20 => o.push_str(&format!("\\u{:04x}", c as u32)),
            c => o.push(c),
        }
    }
    o
}

fn main() {
    let args: Vec<String> = env::args().collect();
    if args.len() != 2 {
        eprintln!("usage: knolo_verify <image>");
        process::exit(2);
    }
    let bytes = match fs::read(&args[1]) {
        Ok(b) => b,
        Err(e) => {
            println!("{{\"valide\":false,\"erreur\":\"{}\"}}", esc(&e.to_string()));
            process::exit(1);
        }
    };
    let direct = knolo_core_rust::inspect_knowledge_image(&bytes);
    let (mode, res) = match direct {
        Ok(v) => ("v5", Ok(v)),
        Err(e_direct) => match knolo_core_rust::migrate_v4_to_v5(&bytes) {
            Ok(m) => ("v4-migre-v5", knolo_core_rust::inspect_knowledge_image(&m.image)),
            Err(_) => ("v5", Err(e_direct)),
        },
    };
    match res {
        Ok(v) => {
            println!(
                "{{\"valide\":{},\"mode\":\"{}\",\"state_root\":\"{}\",\"commit_digest\":\"{}\",\"octets\":{}}}",
                v.valid, mode, esc(&v.state_root), esc(&v.commit_digest), bytes.len()
            );
            process::exit(if v.valid { 0 } else { 1 });
        }
        Err(e) => {
            println!("{{\"valide\":false,\"mode\":\"{}\",\"erreur\":\"{}\"}}", mode, esc(&format!("{:?}", e)));
            process::exit(1);
        }
    }
}
