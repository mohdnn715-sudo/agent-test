if run_clicked:
    if not active_sources:
        st.error(t["no_src_err"])
    elif not final_niche:
        st.error(t["no_query_err"])
    elif send_email_opt and (invalid_recipients or not valid_recipients):
        st.error(t["invalid_email_err"])
    else:
        save_sources(sources_list)
        target_loc = location.strip() or ("السعودية" if lang == "ar" else "Saudi Arabia")
        with st.status(t["running"], expanded=True) as status:
            try:
                new_df, combined_df = run_lead_generation(
                    niche=final_niche,
                    location=target_loc,
                    active_sources=active_sources,
                    date_from=date_from,
                    date_to=date_to,
                    language=lang,
                    use_website_scraper=use_website,
                    use_google_maps=use_maps,
                    send_email=False,
                )
                new_cnt = len(new_df) if new_df is not None else 0
                tot_cnt = len(combined_df) if combined_df is not None else 0

                if send_email_opt and valid_recipients and os.path.exists(excel_file):
                    sent = dispatch_custom_email(
                        excel_path=excel_file,
                        recipients=valid_recipients,
                        niche=final_niche,
                        location=target_loc,
                        lang=lang,
                        new_count=new_cnt,
                        total_count=tot_cnt,
                    )
                    if sent:
                        st.success(
                            t["email_sent_ok"].format(
                                count=len(valid_recipients),
                                emails=", ".join(valid_recipients),
                            )
                        )
                    else:
                        st.warning(t["email_sent_warn"])

                if new_cnt > 0:
                    status.update(label=t["done_new"].format(n=new_cnt, tot=tot_cnt), state="complete")
                else:
                    status.update(label=t["no_new"], state="complete")
            except PermissionError:
                status.update(state="error")
                st.error(t["excel_locked"])
            except Exception as e:
                status.update(state="error")
                st.exception(e)
